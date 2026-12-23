"""Main AI evaluation pipeline combining all Phase 1 modules.

Execution flow:
    INPUT -> TEXT PREPROCESSING -> SEMANTIC SIMILARITY -> KEYWORD ANALYSIS
          -> CONCEPT EVALUATION -> RUBRIC-BASED MARK CALCULATION
          -> FEEDBACK GENERATION -> FINAL EVALUATION RESULT
"""

from __future__ import annotations

import logging
import re
from typing import Dict, List, Optional, Sequence, Union

from evaluation.concept_analysis import (
    ConceptAnalysisResult,
    ConceptInput,
    evaluate_concepts,
)
from evaluation.config import EngineConfig
from evaluation.feedback_generator import generate_feedback
from evaluation.keyword_analysis import (
    KeywordAnalysisResult,
    analyze_keywords,
    extract_candidate_keywords,
)
from evaluation.marks_calculation import (
    RubricSpec,
    calculate_marks,
    validate_and_normalize_rubric,
)
from evaluation.preprocessing import preprocess_text
from evaluation.semantic_similarity import (
    SemanticModelError,
    SemanticSimilarityEngine,
    get_default_engine,
)

logger = logging.getLogger(__name__)


def _is_unreadable_text(text: str) -> bool:
    """Detect symbol-only / gibberish inputs lacking readable words."""
    if not text.strip():
        return True
    alpha_chars = sum(1 for ch in text if ch.isalpha())
    total_non_space = sum(1 for ch in text if not ch.isspace())
    if total_non_space == 0:
        return True
    # Almost purely symbols/punctuation
    if alpha_chars == 0:
        return True
    if alpha_chars / total_non_space < 0.25 and len(text.split()) <= 4:
        return True
    # Check repeated gibberish characters (e.g. "asdfghjkl" without spaces or "aaaaaaa")
    if re.search(r"(.)\1{6,}", text.lower()):
        return True
    return False


def _derive_proxy_concepts(reference_answer: str) -> List[Dict[str, object]]:
    """Derive clean reference concept clauses when teacher provides no concept list."""
    prep = preprocess_text(reference_answer)
    if prep.is_empty:
        return []
    concepts: List[Dict[str, object]] = []
    for sentence in prep.sentences:
        # Split long multi-clause sentences on semicolons for finer concept coverage
        sub_clauses = [c.strip() for c in sentence.split(";") if len(c.strip().split()) >= 2]
        if not sub_clauses:
            sub_clauses = [sentence.strip()]
        for clause in sub_clauses:
            concepts.append(
                {
                    "name": clause,
                    "description": clause,
                }
            )
    return concepts


def _compute_confidence_and_review(
    is_empty: bool,
    is_unreadable: bool,
    student_word_count: int,
    semantic_valid: bool,
    semantic_score: float,
    keyword_result: KeywordAnalysisResult,
    concept_result: ConceptAnalysisResult,
    has_explicit_concepts: bool,
    has_explicit_keywords: bool,
    config: EngineConfig,
    runtime_error: Optional[str] = None,
) -> tuple[float, bool, List[str]]:
    """Compute evaluation confidence (separate from semantic similarity) and review flags."""
    rc = config.review
    reasons: List[str] = []

    if runtime_error:
        reasons.append(f"Model/pipeline error occurred: {runtime_error}")
        return 0.0, True, reasons

    if is_empty:
        reasons.append("Student answer is empty.")
        return 1.0, True, reasons

    if is_unreadable:
        reasons.append("Student answer appears unreadable or contains mostly non-text symbols.")
        return 0.15, True, reasons

    if not semantic_valid:
        reasons.append("Semantic similarity evidence is unavailable.")

    # Measure disagreement among available grading signals
    signals: List[float] = []
    if semantic_valid:
        signals.append(semantic_score)
    if keyword_result.total_unique_keywords > 0:
        signals.append(keyword_result.weighted_coverage)
    if concept_result.total_unique_concepts > 0:
        signals.append(concept_result.coverage)

    disagreement = (max(signals) - min(signals)) if len(signals) >= 2 else 0.0
    agreement_score = max(0.0, 1.0 - disagreement)

    # Evidence sufficiency (explicit rubric concepts/keywords raise confidence)
    evidence_score = 1.0
    if not has_explicit_concepts:
        evidence_score -= 0.18
    if not has_explicit_keywords:
        evidence_score -= 0.10
    if not semantic_valid:
        evidence_score -= 0.35
    if concept_result.contradiction_detected:
        evidence_score -= 0.30
    evidence_score = max(0.0, min(1.0, evidence_score))

    # Answer-length sufficiency
    if student_word_count < rc.min_answer_words:
        length_score = 0.20
    elif student_word_count < rc.very_short_answer_words:
        length_score = 0.65
    else:
        length_score = 1.0

    confidence = (
        rc.confidence_semantic_agreement_weight * agreement_score
        + rc.confidence_evidence_weight * evidence_score
        + rc.confidence_length_weight * length_score
    )
    confidence = round(max(0.0, min(1.0, confidence)), 4)

    if student_word_count < rc.min_answer_words:
        reasons.append(
            f"Insufficient answer evidence ({student_word_count} word(s)); manual check recommended."
        )
    if disagreement > rc.max_component_disagreement:
        reasons.append(
            f"Evaluation signals strongly disagree (spread={disagreement:.2f}: "
            f"semantic={semantic_score:.2f}, keyword={keyword_result.weighted_coverage:.2f}, "
            f"concept={concept_result.coverage:.2f})."
        )
    if (
        concept_result.total_unique_concepts > 0
        and semantic_score - concept_result.coverage > rc.high_similarity_low_concept_gap
    ):
        reasons.append(
            "High semantic similarity despite low concept coverage."
        )
    if (
        keyword_result.total_unique_keywords > 0
        and semantic_valid
        and keyword_result.weighted_coverage - semantic_score > rc.high_keyword_low_semantic_gap
    ):
        reasons.append(
            "High keyword overlap despite low semantic similarity."
        )
    if concept_result.contradiction_detected:
        reasons.append("Potential factual contradiction detected against reference answer.")
    if confidence < rc.min_confidence:
        reasons.append(
            f"Evaluation confidence ({confidence:.2f}) is below threshold ({rc.min_confidence:.2f})."
        )

    # Deduplicate reasons while preserving order
    reasons = list(dict.fromkeys(reasons))
    requires_review = len(reasons) > 0
    return confidence, requires_review, reasons


def evaluate_answer(
    question: str,
    reference_answer: str,
    student_answer: Optional[str],
    rubric: RubricSpec,
    max_marks: Union[int, float],
    *,
    concepts: Optional[Sequence[ConceptInput]] = None,
    keywords: Optional[Sequence[str]] = None,
    custom_synonyms: Optional[Dict[str, Sequence[str]]] = None,
    config: Optional[EngineConfig] = None,
    engine: Optional[SemanticSimilarityEngine] = None,
) -> Dict[str, object]:
    """Run the complete Phase 1 AI answer evaluation pipeline.

    Args:
        question: Exam question text.
        reference_answer: Teacher-provided ideal reference answer.
        student_answer: Student's written answer (empty/None handled safely).
        rubric: Mapping of rubric criterion names to max marks or config dicts.
        max_marks: Total maximum marks for the question.
        concepts: Optional teacher-defined concepts (strings, dicts, or
            ``ConceptDefinition`` objects). If omitted, sentence-level proxy
            concepts are derived from ``reference_answer``.
        keywords: Optional target keywords. If omitted, candidate keywords are
            extracted from ``reference_answer``.
        custom_synonyms: Optional extra synonym mappings.
        config: Optional ``EngineConfig`` overriding defaults.
        engine: Optional pre-initialized ``SemanticSimilarityEngine``.

    Returns:
        Structured dictionary containing similarity, keyword analysis, concept
        analysis, criterion-wise rubric marks, total marks, percentage,
        feedback, confidence indicator, and manual review flag.
    """
    cfg = config or EngineConfig()

    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question must be a non-empty string.")
    if not isinstance(reference_answer, str) or not reference_answer.strip():
        raise ValueError("Reference answer must be a non-empty string.")
    if student_answer is not None and not isinstance(student_answer, str):
        raise TypeError(
            f"Student answer must be a string or None, got {type(student_answer).__name__}."
        )

    # Validate rubric and max marks early (fail fast with clear error)
    validated_max, _ = validate_and_normalize_rubric(rubric, max_marks)

    # STEP 1: Text preprocessing (dual representation)
    stu_prep = preprocess_text(student_answer)
    ref_prep = preprocess_text(reference_answer)
    is_empty = stu_prep.is_empty
    is_unreadable = (not is_empty) and _is_unreadable_text(stu_prep.original_text)

    # Prepare keyword and concept lists
    has_explicit_keywords = keywords is not None and len(keywords) > 0
    active_keywords = (
        list(keywords)
        if has_explicit_keywords and keywords is not None
        else extract_candidate_keywords(reference_answer, max_keywords=8)
    )

    has_explicit_concepts = concepts is not None and len(concepts) > 0
    active_concepts: Sequence[ConceptInput] = (
        list(concepts)
        if has_explicit_concepts and concepts is not None
        else _derive_proxy_concepts(reference_answer)
    )

    # STEP 2: Semantic similarity
    active_engine = engine or get_default_engine(cfg.model_name)
    runtime_error: Optional[str] = None
    model_used = active_engine.active_model_name

    if is_empty or is_unreadable:
        sem_score = 0.0
        sem_raw = 0.0
        sem_valid = False
        sem_note = (
            "Student answer is empty."
            if is_empty
            else "Student answer appears unreadable."
        )
    else:
        try:
            sim_result = active_engine.compute_similarity(
                ref_prep.semantic_text, stu_prep.semantic_text
            )
            sem_score = sim_result.score
            sem_raw = sim_result.raw_cosine
            sem_valid = sim_result.is_valid
            sem_note = sim_result.note
            model_used = sim_result.model_name
        except SemanticModelError as exc:
            logger.error("Semantic model error during evaluation: %s", exc)
            runtime_error = str(exc)
            sem_score = 0.0
            sem_raw = 0.0
            sem_valid = False
            sem_note = f"Semantic similarity failed: {exc}"

    # STEP 3: Keyword analysis
    keyword_result = analyze_keywords(
        student_answer="" if is_unreadable else student_answer,
        keywords=active_keywords,
        custom_synonyms=custom_synonyms,
        config=cfg.keyword,
        reference_answer=reference_answer,
    )

    # STEP 4: Concept-based evaluation
    if is_empty or is_unreadable or runtime_error:
        concept_result = evaluate_concepts(
            student_answer="",
            concepts=active_concepts,
            reference_answer=reference_answer,
            engine=active_engine,
            config=cfg.concept,
        )
    else:
        try:
            concept_result = evaluate_concepts(
                student_answer=student_answer,
                concepts=active_concepts,
                reference_answer=reference_answer,
                engine=active_engine,
                config=cfg.concept,
            )
        except SemanticModelError as exc:
            logger.error("Concept evaluation model error: %s", exc)
            runtime_error = runtime_error or str(exc)
            concept_result = evaluate_concepts(
                student_answer="",
                concepts=active_concepts,
                reference_answer=reference_answer,
                engine=active_engine,
                config=cfg.concept,
            )

    # STEP 5: Rubric-based partial mark calculation
    marks_result = calculate_marks(
        rubric=rubric,
        max_marks=validated_max,
        semantic_similarity=sem_score,
        keyword_result=keyword_result,
        concept_result=concept_result,
        student_answer="" if is_unreadable else student_answer,
        reference_answer=reference_answer,
        config=cfg.scoring,
    )

    # STEP 6: Feedback generation
    feedback_report = generate_feedback(
        semantic_similarity=sem_score,
        keyword_result=keyword_result,
        concept_result=concept_result,
        marks_result=marks_result,
        is_empty_answer=(is_empty or is_unreadable),
    )

    # STEP 7: Evaluation confidence and manual-review decision
    confidence, requires_manual_review, review_reasons = _compute_confidence_and_review(
        is_empty=is_empty,
        is_unreadable=is_unreadable,
        student_word_count=stu_prep.word_count,
        semantic_valid=sem_valid,
        semantic_score=sem_score,
        keyword_result=keyword_result,
        concept_result=concept_result,
        has_explicit_concepts=has_explicit_concepts,
        has_explicit_keywords=has_explicit_keywords,
        config=cfg,
        runtime_error=runtime_error,
    )

    return {
        "question": question.strip(),
        "maximum_marks": round(validated_max, 2),
        "semantic_similarity": round(sem_score, 4),
        "keyword_analysis": {
            "matched_keywords": keyword_result.matched_keywords,
            "missing_keywords": keyword_result.missing_keywords,
            "duplicate_keywords_ignored": keyword_result.duplicate_keywords_ignored,
            "coverage": round(keyword_result.coverage, 4),
            "weighted_coverage": round(keyword_result.weighted_coverage, 4),
            "is_keyword_only_style": keyword_result.is_keyword_only_style,
            "details": [d.to_dict() for d in keyword_result.details],
        },
        "concept_analysis": {
            "covered_concepts": concept_result.covered_concepts,
            "partially_covered_concepts": concept_result.partially_covered_concepts,
            "missing_concepts": concept_result.missing_concepts,
            "duplicate_concepts_ignored": concept_result.duplicate_concepts_ignored,
            "coverage": round(concept_result.coverage, 4),
            "strict_coverage": round(concept_result.strict_coverage, 4),
            "contradiction_detected": concept_result.contradiction_detected,
            "contradiction_reasons": concept_result.contradiction_reasons,
            "details": [d.to_dict() for d in concept_result.details],
        },
        "rubric_evaluation": marks_result.rubric_evaluation,
        "rubric_details": [c.to_detail_dict() for c in marks_result.criterion_details],
        "total_marks": round(marks_result.total_marks, 2),
        "percentage": round(marks_result.percentage, 2),
        "feedback": feedback_report.messages,
        "feedback_details": feedback_report.to_dict(),
        "evaluation_confidence": confidence,
        "requires_manual_review": requires_manual_review,
        "manual_review_reasons": review_reasons,
        "penalties_applied": marks_result.penalties_applied,
        "metadata": {
            "model_used": model_used,
            "raw_cosine_similarity": round(sem_raw, 4),
            "semantic_note": sem_note,
            "used_auto_keywords": not has_explicit_keywords,
            "used_auto_concepts": not has_explicit_concepts,
            "student_word_count": stu_prep.word_count,
            "reference_word_count": ref_prep.word_count,
            "explanation_depth_score": marks_result.explanation_depth_score,
            "example_presence_score": marks_result.example_presence_score,
            "is_irrelevant": marks_result.is_irrelevant,
            "scoring_notes": marks_result.scoring_notes,
        },
    }
