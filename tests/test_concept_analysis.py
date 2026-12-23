"""Unit tests for evaluation.concept_analysis."""

import pytest

from evaluation.concept_analysis import (
    ConceptDefinition,
    detect_answer_contradiction,
    evaluate_concepts,
    normalize_concepts,
)


class TestConceptNormalization:
    def test_deduplicates_concepts(self):
        concepts, duplicates = normalize_concepts(
            [
                "Data storage",
                "data storage",
                {"name": "Data Storage", "description": "Storing records"},
                {"name": "Data security", "aliases": ["protection"]},
            ]
        )
        assert len(concepts) == 2
        assert len(duplicates) == 2
        assert concepts[1].aliases == ("protection",)

    def test_invalid_weight_raises(self):
        with pytest.raises(ValueError, match="must be positive"):
            normalize_concepts([{"name": "Storage", "weight": -1}])


class TestConceptEvaluation:
    def test_dbms_concepts_with_missing_security(self):
        concepts = [
            {
                "name": "Database definition",
                "description": "DBMS is software used to define, create, and organize databases.",
                "aliases": ["software for databases", "what is dbms"],
            },
            {
                "name": "Data storage",
                "description": "Storing and persisting structured data efficiently.",
                "aliases": ["store information", "saving records"],
            },
            {
                "name": "Data retrieval",
                "description": "Retrieving and querying stored data when needed.",
                "aliases": ["fetch data", "access information"],
            },
            {
                "name": "Data security",
                "description": "Protecting data from unauthorized access through authentication and encryption.",
                "aliases": ["access control", "data protection"],
            },
            {
                "name": "Data management",
                "description": "Managing, updating, and maintaining data integrity.",
                "aliases": ["manage information", "organize data"],
            },
        ]
        student = (
            "DBMS is software used to store and manage information. "
            "It helps users retrieve data."
        )
        result = evaluate_concepts(student, concepts)
        assert "Data storage" in result.covered_concepts or "Data storage" in result.partially_covered_concepts
        assert "Data retrieval" in result.covered_concepts or "Data retrieval" in result.partially_covered_concepts
        assert "Data security" in result.missing_concepts
        assert 0.5 <= result.coverage < 1.0
        # Evidence should be populated for covered concepts
        for d in result.details:
            if d.status in ("present", "partial"):
                assert len(d.evidence) > 0
            assert d.explanation != ""

    def test_single_shared_word_does_not_mark_missing_concept_present(self):
        concepts = [
            {"name": "Data storage", "description": "Storing records persistently on disk."},
            {"name": "Data security", "description": "Encryption and authorization protecting data."},
        ]
        student = "The system focuses only on data storage of raw data files."
        result = evaluate_concepts(student, concepts)
        assert "Data security" in result.missing_concepts

    def test_empty_student_answer(self):
        result = evaluate_concepts("", ["Data storage", "Data security"])
        assert result.coverage == 0.0
        assert result.covered_concepts == []
        assert result.missing_concepts == ["Data storage", "Data security"]

    def test_contradiction_detected_for_negation_flip(self):
        ref = "Python is a high-level interpreted programming language."
        stu = "Python is not a high-level programming language; it is purely machine code."
        is_contra, reason = detect_answer_contradiction(ref, stu)
        assert is_contra is True
        assert reason != ""

    def test_contradiction_detected_for_antonym_swap(self):
        ref = "A stack follows the LIFO principle for removing elements."
        stu = "A stack follows the FIFO principle for removing elements."
        is_contra, reason = detect_answer_contradiction(ref, stu)
        assert is_contra is True
        assert "fifo" in reason.lower() or "lifo" in reason.lower()

    def test_concept_definition_object_support(self):
        cdefs = [ConceptDefinition(name="Data storage", description="Saving data on disk")]
        result = evaluate_concepts("DBMS saves records on disk.", cdefs)
        assert result.total_unique_concepts == 1
        assert result.coverage > 0.0

    def test_comparison_question_does_not_trigger_false_contradiction(self):
        ref = (
            "TCP is connection-oriented and slower due to overhead, while UDP is "
            "connectionless and faster for real-time applications."
        )
        stu = (
            "TCP is slower and connection-oriented with reliable delivery, whereas "
            "UDP is faster and connectionless without guarantees."
        )
        is_contra, reason = detect_answer_contradiction(ref, stu)
        assert is_contra is False, f"Unexpected contradiction: {reason}"

    def test_exact_alias_preserved_without_synonym_collision(self):
        concepts = [
            {
                "name": "Example",
                "description": "Real-time applications such as VoIP or video streaming.",
                "aliases": ["VoIP", "DNS"],
            }
        ]
        result = evaluate_concepts(
            "For real-time tasks, engineers prefer lightweight datagrams in VoIP calls over handshakes.",
            concepts,
        )
        assert "Example" in result.covered_concepts or "Example" in result.partially_covered_concepts
