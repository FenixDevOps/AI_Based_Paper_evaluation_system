"""Unit tests for evaluation.feedback_generator."""

from evaluation.concept_analysis import ConceptAnalysisResult, ConceptMatchDetail
from evaluation.feedback_generator import generate_feedback
from evaluation.keyword_analysis import KeywordAnalysisResult
from evaluation.marks_calculation import calculate_marks


def test_feedback_identifies_strengths_missing_and_suggestions():
    kw = KeywordAnalysisResult(
        matched_keywords=["Data storage", "Data retrieval"],
        missing_keywords=["Data security"],
        coverage=0.67,
        weighted_coverage=0.67,
        total_unique_keywords=3,
    )
    concepts = ConceptAnalysisResult(
        covered_concepts=["Database definition", "Data storage", "Data retrieval"],
        missing_concepts=["Data security"],
        coverage=0.75,
        strict_coverage=0.75,
        total_unique_concepts=4,
        details=[
            ConceptMatchDetail("Database definition", "present", 0.85, 0.85, 0.85, "DBMS is software.", "Database definition", "Covered."),
            ConceptMatchDetail("Data storage", "present", 0.80, 0.80, 0.80, "used to store data", "Data storage", "Covered."),
            ConceptMatchDetail("Data retrieval", "present", 0.80, 0.80, 0.80, "retrieve data", "Data retrieval", "Covered."),
            ConceptMatchDetail("Data security", "missing", 0.12, 0.12, 0.0, "", "Data security", "Missing."),
        ],
    )
    rubric = {"Definition": 2, "Explanation": 3, "Important concepts": 3, "Example": 2}
    marks = calculate_marks(
        rubric=rubric,
        max_marks=10,
        semantic_similarity=0.78,
        keyword_result=kw,
        concept_result=concepts,
        student_answer="DBMS is software used to store and retrieve data.",
        reference_answer="DBMS is software used to store, retrieve, and secure data. For example, MySQL.",
    )
    report = generate_feedback(0.78, kw, concepts, marks)
    joined_all = " ".join(
        report.strengths
        + report.missing_points
        + report.suggestions
        + report.deduction_explanations
    ).lower()
    assert "data storage" in joined_all
    assert "data security" in joined_all
    assert "example" in joined_all
    assert len(report.messages) > 0


def test_feedback_for_empty_answer():
    kw = KeywordAnalysisResult(missing_keywords=["Data storage"], total_unique_keywords=1)
    concepts = ConceptAnalysisResult(missing_concepts=["Data storage"], total_unique_concepts=1)
    marks = calculate_marks({"Definition": 5, "Explanation": 5}, 10, 0.0, kw, concepts, "")
    report = generate_feedback(0.0, kw, concepts, marks, is_empty_answer=True)
    assert "0 marks" in " ".join(report.messages).lower()
    assert len(report.deduction_explanations) == 1
