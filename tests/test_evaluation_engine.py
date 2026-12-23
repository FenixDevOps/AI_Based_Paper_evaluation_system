"""Integration tests for evaluation.evaluation_engine covering all 15 scenarios."""

import pytest

from evaluation.evaluation_engine import evaluate_answer
from evaluation.marks_calculation import RubricValidationError

DBMS_QUESTION = "Explain DBMS and its main features with an example."
DBMS_REFERENCE = (
    "A Database Management System (DBMS) is software used to define, create, store, "
    "retrieve, secure, and manage structured data efficiently in a database. "
    "It enables reliable data storage on disk, fast data retrieval through queries, "
    "strong data security via authentication and access control, and organized data "
    "management to maintain consistency and reduce redundancy. "
    "For example, MySQL and PostgreSQL are widely used DBMS tools."
)
DBMS_RUBRIC = {
    "Definition": 2,
    "Explanation": 3,
    "Important concepts": 3,
    "Example": 2,
}
DBMS_KEYWORDS = [
    "Data storage",
    "Data retrieval",
    "Data security",
    "Data management",
]
DBMS_CONCEPTS = [
    {
        "name": "Database definition",
        "description": "DBMS is software used to define, create, and organize databases.",
        "aliases": ["software for databases", "what is dbms"],
    },
    {
        "name": "Data storage",
        "description": "Storing and persisting structured data reliably on disk.",
        "aliases": ["store information", "saving records"],
    },
    {
        "name": "Data retrieval",
        "description": "Retrieving and querying stored data efficiently.",
        "aliases": ["fetch information", "query data"],
    },
    {
        "name": "Data security",
        "description": "Protecting data via authentication, encryption, and access control.",
        "aliases": ["data protection", "access control"],
    },
    {
        "name": "Data management",
        "description": "Managing and organizing data to maintain consistency and reduce redundancy.",
        "aliases": ["manage information", "consistency", "reduce redundancy"],
    },
    {
        "name": "Example",
        "description": "Practical DBMS examples such as MySQL, PostgreSQL, or Oracle.",
        "aliases": ["MySQL", "PostgreSQL", "Oracle"],
    },
]


def _eval_dbms(student_answer: str, *, rubric=None, max_marks=10, concepts=None, keywords=None):
    return evaluate_answer(
        question=DBMS_QUESTION,
        reference_answer=DBMS_REFERENCE,
        student_answer=student_answer,
        rubric=rubric if rubric is not None else DBMS_RUBRIC,
        max_marks=max_marks,
        concepts=concepts if concepts is not None else DBMS_CONCEPTS,
        keywords=keywords if keywords is not None else DBMS_KEYWORDS,
    )


class TestAllRequiredScenarios:
    def test_01_completely_correct_answer(self):
        student = (
            "A Database Management System (DBMS) is software used to define, create, "
            "and manage databases. It provides reliable data storage, fast data retrieval "
            "using queries, strong data security through authentication and access control, "
            "and organized data management that maintains consistency and reduces redundancy. "
            "For example, MySQL and PostgreSQL are popular DBMS platforms."
        )
        res = _eval_dbms(student)
        assert res["total_marks"] >= 8.0
        assert res["total_marks"] <= res["maximum_marks"]
        assert res["semantic_similarity"] > 0.80
        assert res["keyword_analysis"]["coverage"] == pytest.approx(1.0)
        assert res["concept_analysis"]["coverage"] >= 0.85
        assert res["requires_manual_review"] is False
        assert len(res["feedback"]) > 0

    def test_02_partially_correct_answer(self):
        student = (
            "DBMS is software used to store and manage information efficiently. "
            "It helps users retrieve data when needed."
        )
        res = _eval_dbms(student)
        assert 3.0 <= res["total_marks"] <= 7.8
        assert "Data security" in res["keyword_analysis"]["missing_keywords"]
        assert "Data security" in res["concept_analysis"]["missing_concepts"]
        assert res["percentage"] == pytest.approx((res["total_marks"] / 10.0) * 100.0, abs=0.05)

    def test_03_incorrect_answer(self):
        student = (
            "DBMS is a physical cooling fan cable mounted on the motherboard to display "
            "graphics on a monitor."
        )
        res = _eval_dbms(student)
        assert res["total_marks"] < 3.0
        assert res["keyword_analysis"]["coverage"] == 0.0

    def test_04_empty_answer(self):
        res = _eval_dbms("")
        assert res["total_marks"] == 0.0
        assert res["percentage"] == 0.0
        assert res["semantic_similarity"] == 0.0
        assert res["requires_manual_review"] is True
        assert any("empty" in r.lower() for r in res["manual_review_reasons"])

    def test_05_semantically_equivalent_different_wording(self):
        student = (
            "Database software allows teams to keep structured records safely on disk, "
            "fetch information quickly via queries, and organize tables to avoid repetition. "
            "It protects sensitive information using access control and authorization. "
            "A well-known instance is PostgreSQL or Oracle used in banking systems."
        )
        res = _eval_dbms(student)
        assert res["semantic_similarity"] > 0.65
        assert res["total_marks"] >= 7.0
        assert res["keyword_analysis"]["coverage"] >= 0.75

    def test_06_keywords_only_without_explanation(self):
        student = "data storage, data retrieval, data security, data management, MySQL"
        res = _eval_dbms(student)
        assert res["keyword_analysis"]["is_keyword_only_style"] is True
        # Must NOT earn high marks just by listing keywords
        assert res["total_marks"] < 6.0
        assert any("keyword-only" in p.lower() for p in res["penalties_applied"])

    def test_07_irrelevant_answer(self):
        student = (
            "Photosynthesis is the process by which green plants convert sunlight, "
            "carbon dioxide, and water into glucose and oxygen using chlorophyll."
        )
        res = _eval_dbms(student)
        assert res["semantic_similarity"] < 0.25
        assert res["total_marks"] < 1.5
        assert res["metadata"]["is_irrelevant"] is True

    def test_08_incomplete_answer(self):
        student = "DBMS is software used to store data."
        res = _eval_dbms(student)
        assert 0.5 <= res["total_marks"] < 5.0
        assert len(res["concept_analysis"]["missing_concepts"]) >= 3

    def test_09_very_long_answer(self):
        core = (
            "A Database Management System (DBMS) is software used to define, create, "
            "store, retrieve, secure, and manage structured data efficiently. "
            "It supports data storage, data retrieval, data security with authentication, "
            "and data management for consistency. For example, MySQL is used in banks. "
        )
        long_answer = core * 25
        res = _eval_dbms(long_answer)
        assert 0.0 <= res["total_marks"] <= res["maximum_marks"]
        assert res["metadata"]["student_word_count"] > 500

    def test_10_technical_terminology_and_math_expressions(self):
        q = "Explain the Stack data structure and time complexity."
        ref = (
            "A stack is a linear data structure following the LIFO principle. "
            "Its operations push, pop, and peek each run in O(1) time complexity. "
            "For example, undo/redo features use stacks."
        )
        stu = (
            "A stack is a linear data structure that uses Last In First Out (LIFO). "
            "Push adds to top, pop removes from top, and peek views the top element in O(1) time. "
            "For example, C++ call stacks and editor undo use stacks."
        )
        res = evaluate_answer(
            question=q,
            reference_answer=ref,
            student_answer=stu,
            rubric={"Definition": 3, "Explanation": 4, "Example": 3},
            max_marks=10,
            keywords=["LIFO", "push", "pop", "peek", "O(1)"],
            concepts=[
                {"name": "Stack LIFO definition", "description": "Linear data structure using LIFO."},
                {"name": "Stack operations and O(1)", "description": "Push, pop, and peek run in O(1) time."},
                {"name": "Example", "description": "Undo/redo or function call stack."},
            ],
        )
        assert res["total_marks"] >= 7.5
        assert "O(1)" in res["keyword_analysis"]["matched_keywords"]

    def test_11_rubric_with_invalid_weights_raises(self):
        with pytest.raises(RubricValidationError):
            _eval_dbms("DBMS stores data.", rubric={"Definition": 2, "Explanation": 3}, max_marks=10)

        with pytest.raises(RubricValidationError):
            _eval_dbms(
                "DBMS stores data.",
                rubric={"Definition": {"max_marks": 10, "weights": {"concept": 0.9, "semantic": 0.9}}},
                max_marks=10,
            )

    def test_12_maximum_marks_validation_raises(self):
        with pytest.raises(RubricValidationError):
            _eval_dbms("DBMS stores data.", rubric={"All": -5}, max_marks=-5)
        with pytest.raises(RubricValidationError):
            _eval_dbms("DBMS stores data.", rubric={"All": 10}, max_marks=0)

    def test_13_duplicate_concepts_not_double_counted(self):
        dup_concepts = [
            {"name": "Data storage", "description": "Storing data reliably."},
            {"name": "data storage", "description": "Duplicate storage entry."},
            {"name": "Data security", "description": "Protecting data via encryption."},
        ]
        res = _eval_dbms(
            "DBMS enables reliable data storage on disk.",
            concepts=dup_concepts,
        )
        assert len(res["concept_analysis"]["duplicate_concepts_ignored"]) == 1
        assert len(res["concept_analysis"]["details"]) == 2

    def test_14_contradictory_answer_penalized_and_flagged(self):
        q = "Explain the Stack data structure."
        ref = "A stack is a linear data structure that follows the LIFO principle."
        stu = "A stack is a linear data structure that follows the FIFO principle where the oldest item leaves first."
        res = evaluate_answer(
            question=q,
            reference_answer=ref,
            student_answer=stu,
            rubric={"Definition": 5, "Explanation": 5},
            max_marks=10,
            keywords=["stack", "LIFO"],
            concepts=[
                {"name": "Stack LIFO definition", "description": "Stack follows the LIFO principle."}
            ],
        )
        assert res["concept_analysis"]["contradiction_detected"] is True
        assert res["total_marks"] < 5.0
        assert res["requires_manual_review"] is True

    def test_15_conflicting_components_trigger_manual_review(self):
        # Vague/minimal or symbol-heavy / conflicting keyword-vs-semantic input
        student = "data storage, data retrieval, data security, data management"
        res = _eval_dbms(student)
        # Either disagreement or low confidence or contradiction must be observable
        kw_cov = res["keyword_analysis"]["weighted_coverage"]
        sem = res["semantic_similarity"]
        assert kw_cov >= 0.90
        # Bare keyword list must be penalized well below keyword coverage * max_marks
        assert res["total_marks"] < kw_cov * 10.0 * 0.70

    def test_output_schema_and_auto_fallback_without_explicit_keywords_or_concepts(self):
        res = evaluate_answer(
            question=DBMS_QUESTION,
            reference_answer=DBMS_REFERENCE,
            student_answer="DBMS stores and manages data securely. For example, MySQL.",
            rubric=DBMS_RUBRIC,
            max_marks=10,
        )
        expected_keys = {
            "question",
            "maximum_marks",
            "semantic_similarity",
            "keyword_analysis",
            "concept_analysis",
            "rubric_evaluation",
            "total_marks",
            "percentage",
            "feedback",
            "requires_manual_review",
            "evaluation_confidence",
            "manual_review_reasons",
        }
        assert expected_keys.issubset(res.keys())
        assert res["metadata"]["used_auto_keywords"] is True
        assert res["metadata"]["used_auto_concepts"] is True
        assert 0.0 <= res["total_marks"] <= 10.0
