"""Explainable rubric-based partial marking module.

Calculates criterion-wise marks from multiple evaluation signals:
- Rubric criteria and weights
- Concept coverage (avoiding double-counting across criteria)
- Semantic similarity evidence
- Keyword coverage evidence
- Explanatory depth / practical example signals
- Contradiction, keyword-only, and irrelevance safeguards

Never relies on ``Final Marks = Similarity * Max Marks``.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple, Union

from evaluation.concept_analysis import ConceptAnalysisResult, ConceptMatchDetail
from evaluation.config import (
    EXAMPLE_MARKERS,
    GENERIC_EXAMPLE_INDICATORS,
    ScoringConfig,
)
from evaluation.keyword_analysis import KeywordAnalysisResult
from evaluation.preprocessing import PreprocessedText, preprocess_text


class RubricValidationError(ValueError):
    """Raised when maximum marks or rubric definitions are invalid."""


@dataclass(frozen=True)
class NormalizedCriterion:
    """Validated rubric criterion with optional scoped concepts and weights."""

    name: str
    criterion_type: str  # "definition", "explanation", "concepts", "example", "general"
    max_marks: float
    description: str = ""
    assigned_concepts: Tuple[str, ...] = ()
    weights: Optional[Dict[str, float]] = None


@dataclass(frozen=True)
class CriterionScore:
    """Detailed score breakdown for a single rubric criterion."""

    name: str
    criterion_type: str
    maximum_marks: float
    awarded_marks: float
    deducted_marks: float
    ratio: float
    evidence_scores: Dict[str, float]
    weights_used: Dict[str, float]
    concepts_evaluated: List[str]
    deduction_reasons: List[str]
    explanation: str

    def to_compact_dict(self) -> Dict[str, object]:
        return {
            "maximum_marks": round(self.maximum_marks, 2),
            "awarded_marks": round(self.awarded_marks, 2),
            "deducted_marks": round(self.deducted_marks, 2),
            "explanation": self.explanation,
        }

    def to_detail_dict(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "criterion_type": self.criterion_type,
            "maximum_marks": round(self.maximum_marks, 2),
            "awarded_marks": round(self.awarded_marks, 2),
            "deducted_marks": round(self.deducted_marks, 2),
            "ratio": round(self.ratio, 4),
            "evidence_scores": {k: round(v, 4) for k, v in self.evidence_scores.items()},
            "weights_used": {k: round(v, 4) for k, v in self.weights_used.items()},
            "concepts_evaluated": self.concepts_evaluated,
            "deduction_reasons": self.deduction_reasons,
            "explanation": self.explanation,
        }


@dataclass
class MarksCalculationResult:
    """Aggregate result of rubric-based automatic marking."""

    maximum_marks: float
    total_marks: float
    percentage: float
    rubric_evaluation: Dict[str, Dict[str, object]] = field(default_factory=dict)
    criterion_details: List[CriterionScore] = field(default_factory=list)
    penalties_applied: List[str] = field(default_factory=list)
    explanation_depth_score: float = 0.0
    example_presence_score: float = 0.0
    is_irrelevant: bool = False
    scoring_notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "maximum_marks": round(self.maximum_marks, 2),
            "total_marks": round(self.total_marks, 2),
            "percentage": round(self.percentage, 2),
            "rubric_evaluation": self.rubric_evaluation,
            "criterion_details": [c.to_detail_dict() for c in self.criterion_details],
            "penalties_applied": self.penalties_applied,
            "explanation_depth_score": round(self.explanation_depth_score, 4),
            "example_presence_score": round(self.example_presence_score, 4),
            "is_irrelevant": self.is_irrelevant,
            "scoring_notes": self.scoring_notes,
        }


RubricSpec = Dict[str, Union[int, float, Dict[str, object]]]


def _validate_positive_number(value: object, label: str) -> float:
    """Validate that value is a finite positive number (rejecting bool)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RubricValidationError(
            f"{label} must be a positive number, got {type(value).__name__} ({value!r})."
        )
    fval = float(value)
    if not math.isfinite(fval) or fval <= 0.0:
        raise RubricValidationError(
            f"{label} must be a finite positive number, got {fval}."
        )
    return fval


def _infer_criterion_type(name: str, description: str = "") -> str:
    """Map a criterion label/description to a transparent scoring profile."""
    combined = f"{name} {description}".lower()
    if any(k in combined for k in ("example", "illustration", "application", "use case", "diagram")):
        return "example"
    if any(k in combined for k in ("definit", "meaning", "introduction", "overview", "what is")):
        return "definition"
    if any(k in combined for k in ("concept", "key point", "feature", "point", "component", "keyword", "fact")):
        return "concepts"
    if any(k in combined for k in ("explain", "explanat", "detail", "working", "process", "mechanism", "reason", "discuss")):
        return "explanation"
    return "general"


def validate_and_normalize_rubric(
    rubric: RubricSpec,
    max_marks: Union[int, float],
) -> Tuple[float, List[NormalizedCriterion]]:
    """Validate maximum marks and rubric criteria consistency.

    Checks:
    - ``max_marks`` is finite and > 0.
    - ``rubric`` is non-empty and every criterion has finite marks > 0.
    - Sum of criterion maximum marks matches ``max_marks`` (within 1e-4).
    - Custom per-criterion weights (if given) are non-negative and sum to 1.0.
    - Explicit concept assignments do not double-count the same concept across
      multiple criteria.
    """
    validated_max = _validate_positive_number(max_marks, "max_marks")

    if not isinstance(rubric, dict) or not rubric:
        raise RubricValidationError("Rubric must be a non-empty dictionary of criteria.")

    criteria: List[NormalizedCriterion] = []
    seen_assigned_concepts: Dict[str, str] = {}
    total_rubric_marks = 0.0

    for raw_name, raw_spec in rubric.items():
        if not isinstance(raw_name, str) or not raw_name.strip():
            raise RubricValidationError("Every rubric criterion must have a non-empty string name.")
        cname = raw_name.strip()

        if isinstance(raw_spec, dict):
            if "maximum_marks" in raw_spec:
                cmax_raw = raw_spec["maximum_marks"]
            elif "max_marks" in raw_spec:
                cmax_raw = raw_spec["max_marks"]
            elif "marks" in raw_spec:
                cmax_raw = raw_spec["marks"]
            else:
                raise RubricValidationError(
                    f"Criterion '{cname}' dictionary must specify 'maximum_marks' or 'max_marks'."
                )
            cmax = _validate_positive_number(cmax_raw, f"Rubric criterion '{cname}' marks")
            cdesc = str(raw_spec.get("description", "") or "").strip()

            # Optional explicit concept scope (prevent duplicate concept counting)
            assigned_list: List[str] = []
            raw_concepts = raw_spec.get("concepts")
            if raw_concepts is not None:
                if not isinstance(raw_concepts, (list, tuple, set)):
                    raise RubricValidationError(
                        f"Criterion '{cname}' concepts must be a list of concept names."
                    )
                for rc in raw_concepts:
                    rc_name = str(rc).strip()
                    if not rc_name:
                        continue
                    key = rc_name.lower()
                    if key in seen_assigned_concepts:
                        raise RubricValidationError(
                            f"Concept '{rc_name}' is assigned to multiple rubric criteria "
                            f"('{seen_assigned_concepts[key]}' and '{cname}'), which would double-count it."
                        )
                    seen_assigned_concepts[key] = cname
                    assigned_list.append(rc_name)

            # Optional custom evidence weights
            raw_weights = raw_spec.get("weights")
            weights_dict: Optional[Dict[str, float]] = None
            if raw_weights is not None:
                if not isinstance(raw_weights, dict) or not raw_weights:
                    raise RubricValidationError(
                        f"Criterion '{cname}' weights must be a non-empty dict."
                    )
                valid_keys = {"concept", "semantic", "keyword", "depth"}
                weights_dict = {}
                for wk, wv in raw_weights.items():
                    if wk not in valid_keys:
                        raise RubricValidationError(
                            f"Unknown weight key '{wk}' in criterion '{cname}'. "
                            f"Allowed keys: {sorted(valid_keys)}."
                        )
                    if isinstance(wv, bool) or not isinstance(wv, (int, float)):
                        raise RubricValidationError(
                            f"Weight '{wk}' in criterion '{cname}' must be numeric."
                        )
                    fwv = float(wv)
                    if not math.isfinite(fwv) or fwv < 0.0:
                        raise RubricValidationError(
                            f"Weight '{wk}' in criterion '{cname}' must be non-negative."
                        )
                    weights_dict[wk] = fwv
                wsum = sum(weights_dict.values())
                if abs(wsum - 1.0) > 1e-4:
                    raise RubricValidationError(
                        f"Weights for criterion '{cname}' must sum to 1.0, got {wsum:.4f}."
                    )
                for k in valid_keys:
                    weights_dict.setdefault(k, 0.0)

            ctype = str(raw_spec.get("type", "") or "").strip().lower()
            if ctype not in {"definition", "explanation", "concepts", "example", "general"}:
                ctype = _infer_criterion_type(cname, cdesc)

            criteria.append(
                NormalizedCriterion(
                    name=cname,
                    criterion_type=ctype,
                    max_marks=cmax,
                    description=cdesc,
                    assigned_concepts=tuple(assigned_list),
                    weights=weights_dict,
                )
            )
        else:
            cmax = _validate_positive_number(raw_spec, f"Rubric criterion '{cname}' marks")
            ctype = _infer_criterion_type(cname)
            criteria.append(
                NormalizedCriterion(
                    name=cname,
                    criterion_type=ctype,
                    max_marks=cmax,
                )
            )

        total_rubric_marks += cmax

    if abs(total_rubric_marks - validated_max) > 1e-4:
        raise RubricValidationError(
            f"Rubric criteria sum ({total_rubric_marks:.2f}) does not equal "
            f"maximum marks ({validated_max:.2f})."
        )

    return validated_max, criteria


def _compute_explanation_depth(
    stu_prep: PreprocessedText,
    ref_prep: PreprocessedText,
    is_keyword_only: bool,
) -> float:
    """Estimate explanatory completeness in [0.0, 1.0] from structure and length."""
    if stu_prep.is_empty:
        return 0.0

    # Sentence / structure quality
    sentence_count = len(stu_prep.sentences)
    word_count = stu_prep.word_count

    if ref_prep.is_empty or ref_prep.word_count == 0:
        length_score = min(1.0, word_count / 35.0)
    else:
        ratio = word_count / ref_prep.word_count
        if ratio >= 0.78:
            length_score = 1.0
        else:
            length_score = max(0.0, ratio / 0.78)

    # Reward multi-sentence explanatory writing gently
    structure_score = 1.0 if sentence_count >= 2 else (0.55 if word_count >= 12 else 0.20)
    # Check connective / explanatory discourse words
    explanatory_words = {
        "because", "therefore", "which", "that", "allows", "enables", "helps",
        "used", "provides", "means", "refers", "ensures", "supports", "example",
        "such", "also", "additionally", "while", "whereas", "however", "thus",
    }
    connector_hits = sum(1 for tok in stu_prep.tokens if tok in explanatory_words)
    connector_score = min(1.0, connector_hits / 2.0)

    depth = 0.68 * length_score + 0.20 * structure_score + 0.12 * connector_score
    if is_keyword_only:
        depth *= 0.25

    return round(max(0.0, min(1.0, depth)), 4)


def _compute_example_score(
    stu_prep: PreprocessedText,
    ref_prep: PreprocessedText,
    semantic_similarity: float,
    concept_details: Sequence[ConceptMatchDetail],
    is_keyword_only: bool,
) -> float:
    """Estimate whether the student provided a relevant practical example."""
    if stu_prep.is_empty or is_keyword_only:
        return 0.0

    text_lower = stu_prep.normalized_lower
    has_marker = any(marker in text_lower for marker in EXAMPLE_MARKERS)

    # Check concrete example indicators present in the student answer
    stu_examples = {
        ind for ind in GENERIC_EXAMPLE_INDICATORS
        if re.search(rf"(?<!\w){re.escape(ind)}(?!\w)", text_lower)
    }
    # Check concrete indicators shared with the reference answer (if any)
    ref_lower = ref_prep.normalized_lower if not ref_prep.is_empty else ""
    ref_examples = {
        ind for ind in GENERIC_EXAMPLE_INDICATORS
        if ref_lower and re.search(rf"(?<!\w){re.escape(ind)}(?!\w)", ref_lower)
    }
    shared_concrete = stu_examples & ref_examples

    # Check if an example-related concept was explicitly evaluated
    example_concept_scores = [
        d.combined_score
        for d in concept_details
        if any(w in d.concept.lower() for w in ("example", "illustration", "application", "instance"))
    ]

    # Guard against rewarding unrelated example markers
    if semantic_similarity < 0.22:
        return 0.0

    if example_concept_scores:
        concept_sig = max(example_concept_scores)
        if has_marker or stu_examples:
            return round(min(1.0, max(concept_sig, 0.75 if shared_concrete else 0.55)), 4)
        return round(min(1.0, concept_sig), 4)

    if shared_concrete:
        return 1.0 if has_marker else 0.85
    if has_marker and stu_examples:
        return 0.90
    if has_marker:
        # Student used "for example ..." / "such as ..." with topical content
        return 0.70 if semantic_similarity >= 0.40 else 0.35
    if stu_examples and semantic_similarity >= 0.35:
        return 0.65

    return 0.0


def _auto_partition_concepts(
    criteria: List[NormalizedCriterion],
    concept_details: Sequence[ConceptMatchDetail],
) -> Dict[str, List[ConceptMatchDetail]]:
    """Assign concepts to rubric criteria without double-counting inside a partition.

    Explicitly assigned concepts are honored first. Unassigned concepts are
    routed cleanly by semantic role (definition -> definition criterion,
    example -> example criterion, remaining -> concepts/general criterion) so
    no concept is silently duplicated in explicit concept partitions.
    """
    by_name = {d.concept.lower(): d for d in concept_details}
    partition: Dict[str, List[ConceptMatchDetail]] = {c.name: [] for c in criteria}
    used: Set[str] = set()

    # 1. Explicit concept assignments
    for c in criteria:
        for cname in c.assigned_concepts:
            detail = by_name.get(cname.lower())
            if detail is not None:
                partition[c.name].append(detail)
                used.add(detail.concept.lower())

    # 2. Automatic role-based routing for remaining concepts
    remaining = [d for d in concept_details if d.concept.lower() not in used]
    def_criteria = [c for c in criteria if c.criterion_type == "definition" and not c.assigned_concepts]
    ex_criteria = [c for c in criteria if c.criterion_type == "example" and not c.assigned_concepts]
    core_criteria = [c for c in criteria if c.criterion_type == "concepts" and not c.assigned_concepts]

    for d in remaining:
        low = d.concept.lower()
        if def_criteria and any(w in low for w in ("definit", "meaning", "what is", "purpose", "overview")):
            partition[def_criteria[0].name].append(d)
        elif ex_criteria and any(w in low for w in ("example", "instance", "application", "illustration")):
            partition[ex_criteria[0].name].append(d)
        elif core_criteria:
            partition[core_criteria[0].name].append(d)

    return partition


def _weights_for_criterion(
    criterion: NormalizedCriterion,
    config: ScoringConfig,
) -> Dict[str, float]:
    """Return normalized evidence weights for a rubric criterion."""
    if criterion.weights is not None:
        return dict(criterion.weights)
    mapping = {
        "definition": config.definition_weights,
        "explanation": config.explanation_weights,
        "concepts": config.concepts_weights,
        "example": config.example_weights,
        "general": config.general_weights,
    }
    return dict(mapping.get(criterion.criterion_type, config.general_weights))


def _round_marks(value: float, max_val: float, decimals: int) -> float:
    """Clamp and round marks safely within [0.0, max_val]."""
    clamped = max(0.0, min(max_val, value))
    return round(clamped, decimals)


def calculate_marks(
    rubric: RubricSpec,
    max_marks: Union[int, float],
    semantic_similarity: float,
    keyword_result: KeywordAnalysisResult,
    concept_result: ConceptAnalysisResult,
    student_answer: Optional[str],
    reference_answer: Optional[str] = None,
    config: Optional[ScoringConfig] = None,
) -> MarksCalculationResult:
    """Calculate explainable criterion-wise and total marks from all signals.

    Args:
        rubric: Mapping of criterion names to max marks or detailed dicts.
        max_marks: Total maximum marks for the question.
        semantic_similarity: Cosine similarity score in [0.0, 1.0].
        keyword_result: Output from ``analyze_keywords``.
        concept_result: Output from ``evaluate_concepts``.
        student_answer: Raw student answer string.
        reference_answer: Optional raw reference answer string.
        config: Optional ``ScoringConfig`` overriding weights/penalties.

    Returns:
        ``MarksCalculationResult`` with validated, bounded marks and reasons.
    """
    cfg = config or ScoringConfig()
    validated_max, criteria = validate_and_normalize_rubric(rubric, max_marks)

    sem_score = max(0.0, min(1.0, float(semantic_similarity)))
    kw_score = (
        max(0.0, min(1.0, float(keyword_result.weighted_coverage)))
        if keyword_result.total_unique_keywords > 0
        else sem_score
    )
    global_concept_score = (
        max(0.0, min(1.0, float(concept_result.coverage)))
        if concept_result.total_unique_concepts > 0
        else kw_score
    )

    stu_prep = preprocess_text(student_answer)
    ref_prep = preprocess_text(reference_answer)
    penalties: List[str] = []
    scoring_notes: List[str] = []

    if stu_prep.is_empty:
        criterion_scores: List[CriterionScore] = []
        rubric_eval: Dict[str, Dict[str, object]] = {}
        for c in criteria:
            cs = CriterionScore(
                name=c.name,
                criterion_type=c.criterion_type,
                maximum_marks=c.max_marks,
                awarded_marks=0.0,
                deducted_marks=c.max_marks,
                ratio=0.0,
                evidence_scores={"concept": 0.0, "semantic": 0.0, "keyword": 0.0, "depth": 0.0},
                weights_used=_weights_for_criterion(c, cfg),
                concepts_evaluated=[],
                deduction_reasons=["Student answer is empty."],
                explanation="0 marks awarded because the student answer is empty.",
            )
            criterion_scores.append(cs)
            rubric_eval[c.name] = cs.to_compact_dict()
        return MarksCalculationResult(
            maximum_marks=validated_max,
            total_marks=0.0,
            percentage=0.0,
            rubric_evaluation=rubric_eval,
            criterion_details=criterion_scores,
            penalties_applied=["Empty answer: 0 marks awarded."],
            explanation_depth_score=0.0,
            example_presence_score=0.0,
            is_irrelevant=True,
            scoring_notes=["No content was provided for evaluation."],
        )

    depth_score = _compute_explanation_depth(
        stu_prep, ref_prep, keyword_result.is_keyword_only_style
    )
    example_score = _compute_example_score(
        stu_prep,
        ref_prep,
        sem_score,
        concept_result.details,
        keyword_result.is_keyword_only_style,
    )

    is_irrelevant = (
        sem_score < cfg.irrelevance_semantic_threshold
        and (
            concept_result.total_unique_concepts == 0
            or global_concept_score < cfg.irrelevance_concept_threshold
        )
    )
    if is_irrelevant:
        penalties.append(
            "Answer appears irrelevant to the reference answer "
            f"(semantic={sem_score:.2f}, concept coverage={global_concept_score:.2f})."
        )

    if keyword_result.is_keyword_only_style:
        penalties.append(
            "Keyword-only style detected: penalties applied to explanatory criteria "
            "due to lack of coherent explanation."
        )

    if concept_result.contradiction_detected:
        penalties.append(
            "Contradiction detected against reference answer; "
            "marks reduced accordingly."
        )

    low_concept_cap_active = (
        concept_result.total_unique_concepts > 0
        and sem_score >= 0.65
        and global_concept_score < cfg.low_concept_threshold
    )
    if low_concept_cap_active:
        penalties.append(
            f"High semantic similarity ({sem_score:.2f}) but low concept coverage "
            f"({global_concept_score:.2f}): capped to prevent rewarding vague phrasing."
        )

    zero_kw_low_concept = (
        keyword_result.total_unique_keywords > 0
        and keyword_result.weighted_coverage == 0.0
        and concept_result.total_unique_concepts > 0
        and global_concept_score < cfg.low_concept_threshold
        and (ref_prep.word_count >= 15 or sem_score < 0.45)
    )
    if zero_kw_low_concept:
        penalties.append(
            "No target keywords matched and concept coverage is very low; "
            "marks heavily reduced despite topical word overlap."
        )

    # Partition concepts across criteria to prevent double-counting
    concept_partition = _auto_partition_concepts(criteria, concept_result.details)

    criterion_scores = []
    rubric_eval = {}

    for c in criteria:
        weights = _weights_for_criterion(c, cfg)
        scoped_details = concept_partition.get(c.name, [])
        if scoped_details:
            c_concept_score = sum(
                1.0 if d.status == "present" else (0.5 if d.status == "partial" else 0.0)
                for d in scoped_details
            ) / len(scoped_details)
            concepts_used = [d.concept for d in scoped_details]
            missing_scoped = [d.concept for d in scoped_details if d.status == "missing"]
            partial_scoped = [d.concept for d in scoped_details if d.status == "partial"]
        else:
            c_concept_score = global_concept_score
            concepts_used = []
            missing_scoped = []
            partial_scoped = []

        # For example criteria, use dedicated example_score in the depth slot
        if c.criterion_type == "example":
            depth_or_example = example_score
            # If student gave NO example signal, award 0.0 for the example criterion
            if example_score == 0.0:
                evidence = {
                    "concept": 0.0,
                    "semantic": 0.0,
                    "keyword": 0.0,
                    "depth": 0.0,
                }
            else:
                evidence = {
                    "concept": c_concept_score if scoped_details else example_score,
                    "semantic": sem_score,
                    "keyword": kw_score,
                    "depth": example_score,
                }
        else:
            depth_or_example = depth_score
            evidence = {
                "concept": c_concept_score,
                "semantic": sem_score,
                "keyword": kw_score,
                "depth": depth_or_example,
            }

        raw_ratio = sum(weights[k] * evidence[k] for k in weights)
        deduction_reasons: List[str] = []

        # Apply targeted safeguards transparently
        if is_irrelevant:
            raw_ratio *= 0.10
            deduction_reasons.append("Answer is off-topic/irrelevant to the reference answer.")

        if zero_kw_low_concept:
            raw_ratio *= cfg.zero_keyword_low_concept_multiplier
            deduction_reasons.append("No required keywords matched and core concepts are missing.")

        if keyword_result.is_keyword_only_style and c.criterion_type in (
            "definition",
            "explanation",
            "example",
            "general",
        ):
            raw_ratio *= cfg.keyword_only_penalty
            deduction_reasons.append("Keywords listed without adequate explanation.")

        if concept_result.contradiction_detected:
            raw_ratio *= cfg.contradiction_penalty_multiplier
            deduction_reasons.append("Direct contradiction detected with the reference answer.")

        if c.criterion_type == "explanation" and depth_score < 0.40 and not is_irrelevant:
            # An ultra-brief answer cannot earn full semantic credit under Explanation
            brevity_factor = max(0.35, depth_score / 0.40)
            raw_ratio *= brevity_factor
            deduction_reasons.append("Explanation is very brief relative to the expected detail.")

        if low_concept_cap_active and raw_ratio > cfg.low_concept_cap_ratio:
            raw_ratio = cfg.low_concept_cap_ratio
            deduction_reasons.append("Capped due to low coverage of required concepts.")

        if missing_scoped:
            deduction_reasons.append(f"Missing scoped concepts: {', '.join(missing_scoped)}.")
        if partial_scoped:
            deduction_reasons.append(
                f"Partially covered concepts: {', '.join(partial_scoped)}."
            )
        if c.criterion_type == "example" and example_score == 0.0:
            deduction_reasons.append("No relevant practical example identified.")
        if (
            c.criterion_type != "example"
            and not missing_scoped
            and not partial_scoped
            and raw_ratio < 0.90
            and concept_result.missing_concepts
            and not scoped_details
        ):
            deduction_reasons.append(
                f"Missing concepts reduced score: {', '.join(concept_result.missing_concepts)}."
            )

        ratio = max(0.0, min(1.0, raw_ratio))
        awarded = _round_marks(ratio * c.max_marks, c.max_marks, cfg.marks_decimal_places)
        deducted = _round_marks(c.max_marks - awarded, c.max_marks, cfg.marks_decimal_places)

        if awarded == c.max_marks:
            explanation = (
                f"Full marks awarded ({awarded:.2f}/{c.max_marks:.2f}) based on strong "
                f"concept, semantic, and supporting evidence."
            )
        elif deduction_reasons:
            explanation = (
                f"Awarded {awarded:.2f}/{c.max_marks:.2f} (deducted {deducted:.2f}). "
                + " ".join(deduction_reasons)
            )
        else:
            explanation = (
                f"Partial marks awarded ({awarded:.2f}/{c.max_marks:.2f}) based on "
                f"concept={evidence['concept']:.2f}, semantic={evidence['semantic']:.2f}, "
                f"keyword={evidence['keyword']:.2f}, depth/example={evidence['depth']:.2f}."
            )

        cs = CriterionScore(
            name=c.name,
            criterion_type=c.criterion_type,
            maximum_marks=c.max_marks,
            awarded_marks=awarded,
            deducted_marks=deducted,
            ratio=round(ratio, 4),
            evidence_scores=evidence,
            weights_used=weights,
            concepts_evaluated=concepts_used,
            deduction_reasons=deduction_reasons,
            explanation=explanation,
        )
        criterion_scores.append(cs)
        rubric_eval[c.name] = cs.to_compact_dict()

    raw_total = sum(cs.awarded_marks for cs in criterion_scores)
    total_marks = _round_marks(raw_total, validated_max, cfg.marks_decimal_places)
    percentage = round(
        max(0.0, min(100.0, (total_marks / validated_max) * 100.0)),
        cfg.percentage_decimal_places,
    )

    scoring_notes.append(
        "Rubric-based marking blends concept coverage, semantic similarity, "
        "keyword evidence, and explanation/example depth per criterion."
    )
    if any(c.concepts_evaluated for c in criterion_scores):
        scoring_notes.append(
            "Concepts are partitioned across criteria to avoid double-counting."
        )

    return MarksCalculationResult(
        maximum_marks=validated_max,
        total_marks=total_marks,
        percentage=percentage,
        rubric_evaluation=rubric_eval,
        criterion_details=criterion_scores,
        penalties_applied=penalties,
        explanation_depth_score=depth_score,
        example_presence_score=example_score,
        is_irrelevant=is_irrelevant,
        scoring_notes=scoring_notes,
    )
