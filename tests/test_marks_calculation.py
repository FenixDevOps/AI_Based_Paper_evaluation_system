"""Unit tests for evaluation.marks_calculation."""

import pytest

from evaluation.concept_analysis import ConceptAnalysisResult, ConceptMatchDetail
from evaluation.keyword_analysis import KeywordAnalysisResult
from evaluation.marks_calculation import (
    RubricValidationError,
    calculate_marks,
    validate_and_normalize_rubric,
)


def _make_kw_result(coverage: float, keyword_only: bool = False) -> KeywordAnalysisResult:
    return KeywordAnalysisResult(
        matched_keywords=["data storage"] if coverage > 0 else [],
        missing_keywords=["data security"] if coverage < 1 else [],
        coverage=coverage,
        weighted_coverage=coverage,
        total_unique_keywords=2,
        is_keyword_only_style=keyword_only,
    )


def _make_concept_result(
    statuses: dict[str, str],
    contradiction: bool = False,
) -> ConceptAnalysisResult:
    details = []
    covered, partial, missing = [], [], []
    earned = 0.0
    for name, status in statuses.items():
        score = 0.85 if status == "present" else (0.45 if status == "partial" else 0.10)
        details.append(
            ConceptMatchDetail(
                concept=name,
                status=status,
                combined_score=score,
                semantic_score=score,
                lexical_score=score,
                evidence="Evidence sentence." if status != "missing" else "",
                matched_query=name,
                explanation=f"{name}: {status}",
                contradiction_detected=contradiction and status == "missing",
            )
        )
        if status == "present":
            covered.append(name)
            earned += 1.0
        elif status == "partial":
            partial.append(name)
            earned += 0.5
        else:
            missing.append(name)
    total = len(statuses)
    return ConceptAnalysisResult(
        covered_concepts=covered,
        partially_covered_concepts=partial,
        missing_concepts=missing,
        coverage=round(earned / total, 4) if total else 0.0,
        strict_coverage=round(len(covered) / total, 4) if total else 0.0,
        total_unique_concepts=total,
        contradiction_detected=contradiction,
        contradiction_reasons=["Negation flip."] if contradiction else [],
        details=details,
    )


class TestRubricValidation:
    def test_valid_simple_rubric(self):
        rubric = {"Definition": 2, "Explanation": 3, "Important concepts": 3, "Example": 2}
        max_m, criteria = validate_and_normalize_rubric(rubric, 10)
        assert max_m == 10.0
        assert len(criteria) == 4

    def test_rubric_sum_mismatch_raises(self):
        with pytest.raises(RubricValidationError, match="does not equal"):
            validate_and_normalize_rubric({"Definition": 2, "Explanation": 5}, 10)

    def test_invalid_max_marks_raises(self):
        with pytest.raises(RubricValidationError):
            validate_and_normalize_rubric({"A": 0}, 0)
        with pytest.raises(RubricValidationError):
            validate_and_normalize_rubric({"A": 5}, -5)
        with pytest.raises(RubricValidationError):
            validate_and_normalize_rubric({"A": 5}, True)  # type: ignore[arg-type]

    def test_invalid_custom_weights_raises(self):
        rubric = {
            "Definition": {
                "max_marks": 10,
                "weights": {"concept": 0.6, "semantic": 0.6},
            }
        }
        with pytest.raises(RubricValidationError, match="sum to 1.0"):
            validate_and_normalize_rubric(rubric, 10)

    def test_duplicate_concept_assignment_across_criteria_raises(self):
        rubric = {
            "Definition": {"max_marks": 5, "concepts": ["Database definition"]},
            "Explanation": {"max_marks": 5, "concepts": ["Database definition"]},
        }
        with pytest.raises(RubricValidationError, match="double-count"):
            validate_and_normalize_rubric(rubric, 10)


class TestMarksCalculation:
    def test_marks_bounded_and_partial_credit(self):
        rubric = {"Definition": 2, "Explanation": 3, "Important concepts": 3, "Example": 2}
        concepts = _make_concept_result(
            {
                "Database definition": "present",
                "Data storage": "present",
                "Data retrieval": "present",
                "Data security": "missing",
                "Example": "missing",
            }
        )
        res = calculate_marks(
            rubric=rubric,
            max_marks=10,
            semantic_similarity=0.78,
            keyword_result=_make_kw_result(0.75),
            concept_result=concepts,
            student_answer="DBMS is software used to store and manage data. It helps retrieve information quickly.",
            reference_answer="DBMS is software used to store, retrieve, secure, and manage data. For example, MySQL.",
        )
        assert 0.0 <= res.total_marks <= 10.0
        assert res.percentage == pytest.approx((res.total_marks / 10.0) * 100.0, abs=0.05)
        # Missing example must prevent full marks on Example criterion
        assert res.rubric_evaluation["Example"]["awarded_marks"] < 2.0

    def test_empty_answer_scores_zero(self):
        rubric = {"Definition": 5, "Explanation": 5}
        res = calculate_marks(
            rubric=rubric,
            max_marks=10,
            semantic_similarity=0.0,
            keyword_result=_make_kw_result(0.0),
            concept_result=_make_concept_result({"Data storage": "missing"}),
            student_answer="",
        )
        assert res.total_marks == 0.0
        assert res.percentage == 0.0

    def test_high_similarity_low_concepts_does_not_get_full_marks(self):
        rubric = {"Definition": 4, "Important concepts": 6}
        res = calculate_marks(
            rubric=rubric,
            max_marks=10,
            semantic_similarity=0.88,
            keyword_result=_make_kw_result(0.5),
            concept_result=_make_concept_result(
                {"A": "missing", "B": "missing", "C": "missing", "D": "missing", "E": "missing"}
            ),
            student_answer="It is an important technology system used widely in modern computers today.",
        )
        assert res.total_marks <= 6.0
        assert any("capped" in p.lower() for p in res.penalties_applied)

    def test_keyword_only_penalized(self):
        rubric = {"Definition": 3, "Explanation": 4, "Important concepts": 3}
        kw = _make_kw_result(1.0, keyword_only=True)
        concepts = _make_concept_result({"Storage": "present", "Security": "present"})
        res_kw_only = calculate_marks(
            rubric=rubric,
            max_marks=10,
            semantic_similarity=0.65,
            keyword_result=kw,
            concept_result=concepts,
            student_answer="data storage, data retrieval, data security, data management",
        )
        assert res_kw_only.total_marks < 7.0
        assert any("keyword-only" in p.lower() for p in res_kw_only.penalties_applied)

    def test_contradictory_answer_penalized(self):
        rubric = {"Definition": 5, "Explanation": 5}
        res = calculate_marks(
            rubric=rubric,
            max_marks=10,
            semantic_similarity=0.80,
            keyword_result=_make_kw_result(1.0),
            concept_result=_make_concept_result({"High-level language": "missing"}, contradiction=True),
            student_answer="Python is not a high-level programming language; it is pure binary.",
        )
        assert res.total_marks < 5.0
        assert any("contradiction" in p.lower() for p in res.penalties_applied)

    def test_decimal_marks_supported(self):
        rubric = {"Definition": 1.5, "Explanation": 2.5, "Example": 1.0}
        res = calculate_marks(
            rubric=rubric,
            max_marks=5.0,
            semantic_similarity=0.85,
            keyword_result=_make_kw_result(0.8),
            concept_result=_make_concept_result({"Def": "present", "Ex": "present"}),
            student_answer="DBMS is software that manages databases. For example, MySQL is widely used.",
            reference_answer="DBMS is software that manages databases. For example, MySQL.",
        )
        assert 0.0 <= res.total_marks <= 5.0
        assert res.maximum_marks == 5.0
