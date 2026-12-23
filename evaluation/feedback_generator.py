"""Rule-based explainable feedback generator.

Produces clear, honest, evidence-grounded feedback directly from the actual
outputs of semantic similarity, keyword analysis, concept analysis, and
rubric-based mark calculation. Makes no unsupported claims and uses no APIs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from evaluation.concept_analysis import ConceptAnalysisResult
from evaluation.keyword_analysis import KeywordAnalysisResult
from evaluation.marks_calculation import MarksCalculationResult


@dataclass
class FeedbackReport:
    """Structured feedback categorized for students and instructors."""

    strengths: List[str] = field(default_factory=list)
    missing_points: List[str] = field(default_factory=list)
    incomplete_explanations: List[str] = field(default_factory=list)
    deduction_explanations: List[str] = field(default_factory=list)
    contradiction_warnings: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    messages: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "strengths": self.strengths,
            "missing_points": self.missing_points,
            "incomplete_explanations": self.incomplete_explanations,
            "deduction_explanations": self.deduction_explanations,
            "contradiction_warnings": self.contradiction_warnings,
            "suggestions": self.suggestions,
            "messages": self.messages,
        }


def _join_natural(items: List[str]) -> str:
    """Join a list of phrases in plain English."""
    clean = [item.strip() for item in items if item.strip()]
    if not clean:
        return ""
    if len(clean) == 1:
        return clean[0]
    if len(clean) == 2:
        return f"{clean[0]} and {clean[1]}"
    return ", ".join(clean[:-1]) + f", and {clean[-1]}"


def generate_feedback(
    semantic_similarity: float,
    keyword_result: KeywordAnalysisResult,
    concept_result: ConceptAnalysisResult,
    marks_result: MarksCalculationResult,
    is_empty_answer: bool = False,
) -> FeedbackReport:
    """Generate evidence-based feedback from completed evaluation modules."""
    report = FeedbackReport()

    if is_empty_answer:
        report.missing_points.append("No answer text was submitted.")
        report.deduction_explanations.append(
            f"All {marks_result.maximum_marks:.2f} marks were deducted because the answer is empty."
        )
        report.suggestions.append(
            "Write a clear answer covering the definition, key concepts, explanation, and a relevant example."
        )
        report.messages = [
            "No answer was provided, so 0 marks were awarded.",
            "Please include a clear explanation of the required concepts and a practical example.",
        ]
        return report

    # 1. Contradictions (highest priority warning)
    if concept_result.contradiction_detected:
        if concept_result.contradiction_reasons:
            for reason in concept_result.contradiction_reasons:
                report.contradiction_warnings.append(
                    f"Potential factual contradiction detected: {reason}"
                )
        else:
            report.contradiction_warnings.append(
                "The answer contains statements that appear to contradict the reference answer."
            )

    # 2. Strengths (strictly grounded in actual matched evidence)
    if marks_result.is_irrelevant:
        report.incomplete_explanations.append(
            "Your answer does not appear to address the question asked."
        )
    else:
        if concept_result.covered_concepts:
            joined = _join_natural(concept_result.covered_concepts)
            report.strengths.append(
                f"Your answer clearly covers {joined}."
            )
        elif semantic_similarity >= 0.65 and not concept_result.contradiction_detected:
            report.strengths.append(
                "Your answer aligns well in overall meaning with the reference answer."
            )

        if keyword_result.matched_keywords:
            joined_kw = _join_natural(keyword_result.matched_keywords)
            report.strengths.append(
                f"You included relevant terms such as {joined_kw}."
            )

        if marks_result.example_presence_score >= 0.65:
            report.strengths.append(
                "You supported your answer with a relevant example."
            )

        strong_criteria = [
            c.name for c in marks_result.criterion_details if c.ratio >= 0.80
        ]
        if strong_criteria:
            report.strengths.append(
                f"Strong performance in rubric criteria: {_join_natural(strong_criteria)}."
            )

    # 3. Missing concepts and keywords
    if concept_result.missing_concepts:
        joined_miss = _join_natural(concept_result.missing_concepts)
        report.missing_points.append(
            f"You did not sufficiently explain {joined_miss}."
        )
    if keyword_result.missing_keywords:
        joined_miss_kw = _join_natural(keyword_result.missing_keywords)
        report.missing_points.append(
            f"Important keywords not found: {joined_miss_kw}."
        )

    # 4. Incomplete explanations
    if concept_result.partially_covered_concepts:
        joined_part = _join_natural(concept_result.partially_covered_concepts)
        report.incomplete_explanations.append(
            f"The following concepts are only partially explained and need more detail: {joined_part}."
        )
    if keyword_result.is_keyword_only_style:
        report.incomplete_explanations.append(
            "Your response lists keywords without sufficient explanation in complete sentences."
        )
    elif marks_result.explanation_depth_score < 0.45 and not marks_result.is_irrelevant:
        report.incomplete_explanations.append(
            "Your explanation is brief and could benefit from clearer, more complete sentences."
        )

    # 5. Criterion-wise mark deductions (skip tiny rounding diffs < 0.05)
    for cs in marks_result.criterion_details:
        if cs.deducted_marks >= 0.05:
            reason_text = (
                " ".join(cs.deduction_reasons)
                if cs.deduction_reasons
                else "Insufficient evidence for full credit in this criterion."
            )
            report.deduction_explanations.append(
                f"Lost {cs.deducted_marks:.2f}/{cs.maximum_marks:.2f} marks in '{cs.name}': {reason_text}"
            )

    # 6. Actionable improvement suggestions
    if concept_result.contradiction_detected:
        report.suggestions.append(
            "Review the core definitions and correct statements that contradict the expected answer."
        )
    if marks_result.is_irrelevant:
        report.suggestions.append(
            "Focus your response directly on the asked topic and address the reference concepts."
        )
    else:
        if concept_result.missing_concepts:
            report.suggestions.append(
                f"Add clear explanations for {_join_natural(concept_result.missing_concepts)}."
            )
        if concept_result.partially_covered_concepts:
            report.suggestions.append(
                f"Expand your explanation of {_join_natural(concept_result.partially_covered_concepts)} with concrete details."
            )
        if keyword_result.is_keyword_only_style:
            report.suggestions.append(
                "Explain each key term in your own words using complete sentences rather than listing keywords."
            )
        has_example_criterion = any(
            c.criterion_type == "example" for c in marks_result.criterion_details
        )
        if (has_example_criterion or marks_result.example_presence_score < 0.50) and marks_result.example_presence_score < 0.65:
            report.suggestions.append(
                "Add a practical example to improve answer completeness."
            )
        if (
            not report.suggestions
            and marks_result.percentage < 95.0
            and keyword_result.missing_keywords
        ):
            report.suggestions.append(
                f"Incorporate key terminology such as {_join_natural(keyword_result.missing_keywords)}."
            )

    if not report.suggestions and marks_result.percentage >= 90.0:
        report.suggestions.append(
            "Your answer is comprehensive and well-aligned with the marking rubric."
        )

    # 7. Concise flat summary message list
    flat: List[str] = []
    flat.extend(report.contradiction_warnings)
    flat.extend(report.strengths[:2])
    flat.extend(report.missing_points[:2])
    flat.extend(report.incomplete_explanations[:2])
    flat.extend(report.suggestions[:2])
    # Deduplicate while preserving order
    report.messages = list(dict.fromkeys(flat))

    return report
