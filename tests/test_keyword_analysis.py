"""Unit tests for evaluation.keyword_analysis."""

import pytest

from evaluation.keyword_analysis import (
    analyze_keywords,
    extract_candidate_keywords,
)


class TestKeywordAnalysis:
    def test_prompt_dbms_example(self):
        keywords = [
            "Data storage",
            "Data retrieval",
            "Data security",
            "Data management",
        ]
        student_answer = (
            "DBMS helps store and retrieve information. "
            "It also provides facilities for managing data."
        )
        result = analyze_keywords(student_answer, keywords)
        assert set(result.matched_keywords) == {
            "Data storage",
            "Data retrieval",
            "Data management",
        }
        assert result.missing_keywords == ["Data security"]
        assert result.coverage == pytest.approx(0.75)

    def test_exact_matches_and_full_coverage(self):
        keywords = ["data storage", "data retrieval", "data security"]
        answer = (
            "DBMS ensures data storage, fast data retrieval, and strong data security."
        )
        result = analyze_keywords(answer, keywords)
        assert result.coverage == pytest.approx(1.0)
        assert result.weighted_coverage == pytest.approx(1.0)
        assert all(d.match_type == "exact" for d in result.details)

    def test_avoids_duplicate_keyword_counting(self):
        keywords = ["Data storage", "data storage", "DATA  STORAGE", "Data security"]
        answer = "DBMS provides reliable data storage."
        result = analyze_keywords(answer, keywords)
        assert result.total_unique_keywords == 2
        assert len(result.duplicate_keywords_ignored) == 2
        assert result.matched_keywords == ["Data storage"]
        assert result.missing_keywords == ["Data security"]
        assert result.coverage == pytest.approx(0.5)

    def test_shared_word_does_not_falsely_match_missing_keyword(self):
        keywords = ["Data storage", "Data security", "Data concurrency"]
        answer = "The system focuses on data storage and keeps data records neatly."
        result = analyze_keywords(answer, keywords)
        assert "Data storage" in result.matched_keywords
        assert "Data security" in result.missing_keywords
        assert "Data concurrency" in result.missing_keywords

    def test_fuzzy_typo_match(self):
        keywords = ["Data management", "Data retrieval"]
        answer = "DBMS handles data managment and efficient data retreival."
        result = analyze_keywords(answer, keywords)
        assert "Data management" in result.matched_keywords
        assert "Data retrieval" in result.matched_keywords
        assert result.coverage == pytest.approx(1.0)

    def test_custom_synonyms(self):
        keywords = ["normalization"]
        answer = "The tables undergo schema decomposition to remove anomalies."
        result = analyze_keywords(
            answer,
            keywords,
            custom_synonyms={"normalization": ["schema decomposition"]},
        )
        assert result.matched_keywords == ["normalization"]
        assert result.details[0].match_type == "synonym"

    def test_empty_student_answer(self):
        result = analyze_keywords("", ["data storage", "data security"])
        assert result.coverage == 0.0
        assert result.matched_keywords == []
        assert result.missing_keywords == ["data storage", "data security"]

    def test_empty_keywords_list(self):
        result = analyze_keywords("DBMS stores data.", [])
        assert result.coverage == 0.0
        assert result.total_unique_keywords == 0

    def test_detects_keyword_only_style(self):
        bare_list = "data storage, data retrieval, data security, data management"
        result = analyze_keywords(bare_list, ["data storage", "data security"])
        assert result.is_keyword_only_style is True

        explained = (
            "DBMS is software that stores data securely and allows users to retrieve "
            "information efficiently using queries."
        )
        result_explained = analyze_keywords(explained, ["data storage", "data security"])
        assert result_explained.is_keyword_only_style is False

    def test_extract_candidate_keywords(self):
        ref = (
            "A database management system stores data, retrieves data efficiently, "
            "and provides security and concurrency control."
        )
        extracted = extract_candidate_keywords(ref, max_keywords=5)
        assert len(extracted) <= 5
        assert "data" in extracted
