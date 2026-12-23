"""Unit tests for evaluation.semantic_similarity."""

import numpy as np
import pytest

from evaluation.semantic_similarity import (
    SemanticSimilarityEngine,
    SimilarityResult,
    compute_semantic_similarity,
)


@pytest.fixture(scope="module")
def engine() -> SemanticSimilarityEngine:
    return SemanticSimilarityEngine(lazy_load=True)


class TestSemanticSimilarity:
    def test_identical_answers_high_similarity(self, engine: SemanticSimilarityEngine):
        text = "Python is a high-level, interpreted programming language."
        res = engine.compute_similarity(text, text)
        assert isinstance(res, SimilarityResult)
        assert res.is_valid is True
        assert res.score > 0.98
        assert 0.0 <= res.score <= 1.0

    def test_paraphrased_answer_recognized_as_similar(self, engine: SemanticSimilarityEngine):
        ref = "Python is a high-level programming language."
        stu = "Python is a programming language that is easy for developers to understand."
        res = engine.compute_similarity(ref, stu)
        assert res.is_valid is True
        assert res.score > 0.65

    def test_irrelevant_answer_low_similarity(self, engine: SemanticSimilarityEngine):
        ref = "A database management system manages, stores, and retrieves structured data securely."
        stu = "Photosynthesis converts sunlight into chemical energy inside plant chloroplasts."
        res = engine.compute_similarity(ref, stu)
        assert res.is_valid is True
        assert res.score < 0.25

    def test_empty_inputs_handled_safely(self, engine: SemanticSimilarityEngine):
        r1 = engine.compute_similarity("DBMS stores data.", "")
        r2 = engine.compute_similarity("DBMS stores data.", None)
        r3 = engine.compute_similarity("", "DBMS stores data.")
        r4 = engine.compute_similarity("   ", "   ")
        for r in (r1, r2, r3, r4):
            assert r.is_valid is False
            assert r.score == 0.0

    def test_batch_similarity_matches_single(self, engine: SemanticSimilarityEngine):
        refs = [
            "DBMS stores and retrieves data.",
            "HTTP is an application layer protocol.",
            "Valid reference.",
        ]
        stus = [
            "Database software saves and fetches information.",
            "Bananas grow in tropical climates.",
            "",
        ]
        batch = engine.compute_batch_similarity(refs, stus)
        assert len(batch) == 3
        assert batch[0].score > batch[1].score
        assert batch[2].is_valid is False
        assert batch[2].score == 0.0
        single0 = engine.compute_similarity(refs[0], stus[0])
        assert abs(batch[0].score - single0.score) < 0.01

    def test_batch_length_mismatch_raises(self, engine: SemanticSimilarityEngine):
        with pytest.raises(ValueError, match="Mismatched batch lengths"):
            engine.compute_batch_similarity(["a", "b"], ["c"])

    def test_single_string_to_encode_raises(self, engine: SemanticSimilarityEngine):
        with pytest.raises(TypeError):
            engine.encode("not a list")  # type: ignore[arg-type]

    def test_similarity_matrix_shape_and_bounds(self, engine: SemanticSimilarityEngine):
        queries = ["data storage", "data security"]
        candidates = ["DBMS saves records on disk.", "Encryption protects sensitive data."]
        mat = engine.compute_similarity_matrix(queries, candidates)
        assert isinstance(mat, np.ndarray)
        assert mat.shape == (2, 2)
        assert np.all(mat >= 0.0) and np.all(mat <= 1.0)
        # Diagonal matches should beat off-diagonal matches
        assert mat[0, 0] > mat[0, 1]
        assert mat[1, 1] > mat[1, 0]

    def test_model_cached_across_instances(self):
        e1 = SemanticSimilarityEngine(lazy_load=False)
        e2 = SemanticSimilarityEngine(lazy_load=False)
        assert e1.is_loaded and e2.is_loaded
        assert e1.load_model() is e2.load_model()

    def test_convenience_function(self):
        res = compute_semantic_similarity(
            "Operating systems manage hardware resources.",
            "An OS controls and allocates computer hardware.",
        )
        assert 0.55 < res.score <= 1.0
