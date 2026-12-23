"""Unit tests for evaluation.preprocessing."""

import pytest

from evaluation.preprocessing import (
    clean_special_characters,
    normalize_punctuation,
    normalize_whitespace,
    preprocess_for_keywords,
    preprocess_for_semantic,
    preprocess_text,
    split_sentences,
    tokenize_text,
)


class TestEmptyAndEdgeInputs:
    def test_none_input(self):
        result = preprocess_text(None)
        assert result.is_empty is True
        assert result.semantic_text == ""
        assert result.tokens == []
        assert result.content_tokens == []
        assert result.sentences == []
        assert result.word_count == 0

    def test_empty_string(self):
        result = preprocess_text("")
        assert result.is_empty is True
        assert result.keyword_text == ""

    def test_whitespace_only(self):
        result = preprocess_text("   \t\n  ")
        assert result.is_empty is True
        assert result.word_count == 0

    def test_invalid_type_raises(self):
        with pytest.raises(TypeError):
            preprocess_text(12345)  # type: ignore[arg-type]

    def test_very_short_answer(self):
        result = preprocess_text("Database.")
        assert result.is_empty is False
        assert result.word_count == 1
        assert "database" in result.content_tokens

    def test_long_answer(self):
        sentence = "A database management system stores, retrieves, secures, and manages structured data efficiently. "
        long_text = sentence * 40
        result = preprocess_text(long_text)
        assert result.is_empty is False
        assert result.word_count > 300
        assert len(result.sentences) == 40


class TestNormalizationAndPreservation:
    def test_whitespace_normalization(self):
        assert normalize_whitespace("  Hello   \t  world \n  foo ") == "Hello world foo"

    def test_punctuation_normalization(self):
        assert normalize_punctuation("Hello   !!!  World ...") == "Hello! World..."
        assert normalize_punctuation("DBMS ,  SQL ;  ACID .") == "DBMS, SQL; ACID."

    def test_special_characters_keep_math_and_tech(self):
        text = "Complexity is O(n log n), x >= 0, a^2 + b^2 = c^2, and C++ ★"
        cleaned = clean_special_characters(text)
        assert "O(n log n)" in cleaned
        assert ">=" in cleaned
        assert "a^2 + b^2 = c^2" in cleaned
        assert "C++" in cleaned
        assert "★" not in cleaned

    def test_preserves_technical_terms_and_numbers(self):
        text = "TCP/IP uses IPv4/IPv6 with UTF-8 encoding, 2NF, 3NF, B-tree, and C++."
        tokens = tokenize_text(text)
        assert "tcp/ip" in tokens
        assert "utf-8" in tokens
        assert "2nf" in tokens
        assert "3nf" in tokens
        assert "b-tree" in tokens
        assert "c++" in tokens

    def test_preserves_math_expressions(self):
        text = "The runtime is O(n^2) when n >= 100 and E = mc^2."
        tokens = tokenize_text(text)
        assert "o(n^2)" in tokens
        assert ">=" in tokens
        assert "100" in tokens
        assert "=" in tokens

    def test_dual_representation_keeps_semantic_text_natural(self):
        text = "Python is NOT a low-level language; it is easy to read and write."
        result = preprocess_text(text)
        # Semantic text keeps full sentence structure and stop words
        assert "is NOT a low-level language" in result.semantic_text
        # Keyword tokens drop stopwords like 'is', 'it', 'to', 'and' but preserve negation 'not'
        assert "not" in result.content_tokens
        assert "low-level" in result.content_tokens
        assert "python" in result.content_tokens
        assert "is" not in result.content_tokens
        assert "the" not in result.content_tokens
        assert "not" in result.negation_tokens

    def test_contraction_expansion_reveals_negation(self):
        tokens = preprocess_for_keywords("DBMS doesn't lose data and can't allow unauthorized access.")
        assert "not" in tokens
        assert "cannot" in tokens

    def test_sentence_splitting_handles_abbreviations_and_decimals(self):
        text = "DBMS handles e.g. MySQL and PostgreSQL. Version 3.14 is stable! Is it fast? Yes."
        sentences = split_sentences(text)
        assert len(sentences) == 4
        assert "e.g." in sentences[0]
        assert "3.14" in sentences[1]

    def test_preprocess_for_semantic_handles_unicode(self):
        text = "“Python” — easy language; x ≥ 5 → fast."
        semantic = preprocess_for_semantic(text)
        assert '"Python"' in semantic
        assert ">=" in semantic
        assert "->" in semantic
