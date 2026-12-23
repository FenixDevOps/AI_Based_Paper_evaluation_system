"""Semantic similarity module using local Sentence Transformers embeddings.

Uses ``sentence-transformers/all-MiniLM-L6-v2`` by default, running completely
locally with no paid APIs or API keys. The model is loaded once and cached for
reuse across all calls and modules (e.g., both full-answer comparison and
concept-level sentence matching).

Note: Semantic similarity measures topical/meaning closeness, NOT factual
correctness. It is strictly one signal among several in the evaluation engine.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from evaluation.config import DEFAULT_MODEL_NAME, FALLBACK_MODEL_NAME
from evaluation.preprocessing import preprocess_for_semantic

logger = logging.getLogger(__name__)

# Process-wide cache mapping (model_name, cache_folder) -> loaded model instance
_MODEL_CACHE: Dict[Tuple[str, str], object] = {}

_DEFAULT_MODELS_DIR = Path(__file__).resolve().parent.parent / "models"


class SemanticModelError(RuntimeError):
    """Raised when the local embedding model cannot be loaded or executed."""


@dataclass(frozen=True)
class SimilarityResult:
    """Structured output for a semantic similarity comparison."""

    score: float
    raw_cosine: float
    model_name: str
    is_valid: bool
    note: str = ""

    def to_dict(self) -> Dict[str, object]:
        """Serialize similarity result to a JSON-friendly dictionary."""
        return {
            "score": round(self.score, 4),
            "raw_cosine": round(self.raw_cosine, 4),
            "model_name": self.model_name,
            "is_valid": self.is_valid,
            "note": self.note,
        }


def _cosine_similarity_normalized(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    """Compute cosine similarity between two 1D vectors safely."""
    norm_a = float(np.linalg.norm(vec_a))
    norm_b = float(np.linalg.norm(vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / (norm_a * norm_b))


def _clamp_01(value: float) -> float:
    """Clamp a raw cosine value into the [0.0, 1.0] reporting range."""
    return float(max(0.0, min(1.0, value)))


class SemanticSimilarityEngine:
    """Reusable Sentence-Transformer engine for semantic similarity analysis."""

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL_NAME,
        fallback_model_name: Optional[str] = FALLBACK_MODEL_NAME,
        cache_folder: Optional[str] = None,
        device: Optional[str] = None,
        lazy_load: bool = True,
    ) -> None:
        """Initialize the semantic similarity engine.

        Args:
            model_name: Hugging Face model identifier or local directory path.
            fallback_model_name: Lighter open-source fallback model if primary
                model download fails. Set to ``None`` to disable fallback.
            cache_folder: Optional folder to store/load downloaded weights.
                Defaults to standard Hugging Face cache unless a local copy
                exists under the project ``models/`` directory.
            device: Optional torch device (e.g. ``"cpu"`` or ``"cuda"``).
            lazy_load: If True, defer loading weights until first encode call.
        """
        self.model_name = model_name
        self.fallback_model_name = fallback_model_name
        self.cache_folder = cache_folder or self._resolve_cache_folder()
        self.device = device
        self._active_model_name: str = model_name
        self._model: Optional[object] = None

        if not lazy_load:
            self.load_model()

    @staticmethod
    def _resolve_cache_folder() -> Optional[str]:
        """Prefer local project models/ folder if populated, else HF cache."""
        if _DEFAULT_MODELS_DIR.exists():
            entries = [
                p for p in _DEFAULT_MODELS_DIR.iterdir() if p.name != ".gitkeep"
            ]
            if entries:
                return str(_DEFAULT_MODELS_DIR)
        return os.environ.get("HF_HOME") or None

    @property
    def active_model_name(self) -> str:
        """Return the model name actually loaded (or configured if unloaded)."""
        return self._active_model_name

    @property
    def is_loaded(self) -> bool:
        """Return whether the underlying model is currently loaded in memory."""
        return self._model is not None

    def load_model(self) -> object:
        """Load the embedding model once and cache it across engine instances."""
        if self._model is not None:
            return self._model

        cache_key = (self.model_name, self.cache_folder or "")
        if cache_key in _MODEL_CACHE:
            self._model = _MODEL_CACHE[cache_key]
            self._active_model_name = self.model_name
            return self._model

        try:
            # Ensure Hugging Face transformers uses PyTorch only and never triggers
            # unrelated TensorFlow imports (faster startup and avoids TF/protobuf issues).
            os.environ.setdefault("USE_TF", "0")
            os.environ.setdefault("USE_TORCH", "1")
            os.environ.setdefault("TRANSFORMERS_NO_TF", "1")
            os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise SemanticModelError(
                "sentence-transformers is not installed. "
                "Install project dependencies with: pip install -r requirements.txt"
            ) from exc

        candidates: List[str] = [self.model_name]
        if self.fallback_model_name and self.fallback_model_name != self.model_name:
            candidates.append(self.fallback_model_name)

        errors: List[str] = []
        for candidate in candidates:
            cand_key = (candidate, self.cache_folder or "")
            if cand_key in _MODEL_CACHE:
                self._model = _MODEL_CACHE[cand_key]
                self._active_model_name = candidate
                return self._model

            try:
                logger.info("Loading sentence-transformer model: %s", candidate)
                kwargs: Dict[str, object] = {}
                if self.cache_folder:
                    kwargs["cache_folder"] = self.cache_folder
                if self.device:
                    kwargs["device"] = self.device
                model = SentenceTransformer(candidate, **kwargs)
                _MODEL_CACHE[cand_key] = model
                _MODEL_CACHE[cache_key] = model
                self._model = model
                self._active_model_name = candidate
                if candidate != self.model_name:
                    logger.warning(
                        "Primary model '%s' failed; using fallback model '%s'.",
                        self.model_name,
                        candidate,
                    )
                return model
            except Exception as exc:
                msg = f"{candidate}: {type(exc).__name__}: {exc}"
                errors.append(msg)
                logger.error("Failed to load model %s", msg)

        raise SemanticModelError(
            "Unable to load any local sentence-transformer model. "
            "Check internet access for first-time download or pre-populate the "
            f"'models/' directory. Errors: {' | '.join(errors)}"
        )

    def encode(
        self,
        texts: Sequence[str],
        batch_size: int = 32,
        normalize_embeddings: bool = True,
    ) -> np.ndarray:
        """Generate dense vector embeddings for a sequence of texts.

        Args:
            texts: Sequence of strings to embed.
            batch_size: Number of texts processed per forward pass.
            normalize_embeddings: L2-normalize outputs for fast cosine scoring.

        Returns:
            2D float32 numpy array of shape ``(len(texts), embedding_dim)``.
        """
        if isinstance(texts, (str, bytes)):
            raise TypeError("Expected a sequence of strings, not a single string.")
        if len(texts) == 0:
            return np.empty((0, 0), dtype=np.float32)

        model = self.load_model()
        cleaned = [preprocess_for_semantic(t) for t in texts]
        try:
            embeddings = model.encode(  # type: ignore[attr-defined]
                cleaned,
                batch_size=batch_size,
                normalize_embeddings=normalize_embeddings,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
        except Exception as exc:
            raise SemanticModelError(
                f"Failed to generate embeddings with '{self._active_model_name}': {exc}"
            ) from exc

        return np.asarray(embeddings, dtype=np.float32)

    def compute_similarity(
        self,
        reference_text: Optional[str],
        student_text: Optional[str],
    ) -> SimilarityResult:
        """Compute semantic cosine similarity between reference and student answers.

        Returns a score consistently scaled in ``[0.0, 1.0]`` (negative cosines
        are clamped to ``0.0`` while preserving ``raw_cosine`` for inspection).
        """
        ref_clean = preprocess_for_semantic(reference_text)
        stu_clean = preprocess_for_semantic(student_text)

        if not ref_clean and not stu_clean:
            return SimilarityResult(
                score=0.0,
                raw_cosine=0.0,
                model_name=self._active_model_name,
                is_valid=False,
                note="Both reference answer and student answer are empty.",
            )
        if not ref_clean:
            return SimilarityResult(
                score=0.0,
                raw_cosine=0.0,
                model_name=self._active_model_name,
                is_valid=False,
                note="Reference answer is empty.",
            )
        if not stu_clean:
            return SimilarityResult(
                score=0.0,
                raw_cosine=0.0,
                model_name=self._active_model_name,
                is_valid=False,
                note="Student answer is empty.",
            )

        embeddings = self.encode([ref_clean, stu_clean], batch_size=2)
        raw_cosine = _cosine_similarity_normalized(embeddings[0], embeddings[1])
        score = _clamp_01(raw_cosine)
        return SimilarityResult(
            score=round(score, 4),
            raw_cosine=round(raw_cosine, 4),
            model_name=self._active_model_name,
            is_valid=True,
            note=(
                "Semantic similarity indicates meaning closeness only; "
                "it does not independently confirm factual correctness."
            ),
        )

    def compute_batch_similarity(
        self,
        references: Sequence[Optional[str]],
        student_answers: Sequence[Optional[str]],
        batch_size: int = 32,
    ) -> List[SimilarityResult]:
        """Compute pairwise semantic similarities efficiently in batches."""
        if len(references) != len(student_answers):
            raise ValueError(
                f"Mismatched batch lengths: {len(references)} references vs "
                f"{len(student_answers)} student answers."
            )
        if not references:
            return []

        ref_cleans = [preprocess_for_semantic(r) for r in references]
        stu_cleans = [preprocess_for_semantic(s) for s in student_answers]

        valid_indices = [
            i for i, (r, s) in enumerate(zip(ref_cleans, stu_cleans)) if r and s
        ]

        results: List[Optional[SimilarityResult]] = [None] * len(references)
        for i, (r, s) in enumerate(zip(ref_cleans, stu_cleans)):
            if not r or not s:
                reason = (
                    "Reference answer is empty."
                    if not r and s
                    else "Student answer is empty."
                    if r and not s
                    else "Both reference answer and student answer are empty."
                )
                results[i] = SimilarityResult(
                    score=0.0,
                    raw_cosine=0.0,
                    model_name=self._active_model_name,
                    is_valid=False,
                    note=reason,
                )

        if valid_indices:
            valid_refs = [ref_cleans[i] for i in valid_indices]
            valid_stus = [stu_cleans[i] for i in valid_indices]
            all_texts = valid_refs + valid_stus
            all_embs = self.encode(all_texts, batch_size=batch_size)
            n = len(valid_indices)
            ref_embs = all_embs[:n]
            stu_embs = all_embs[n:]
            for offset, idx in enumerate(valid_indices):
                raw_cos = _cosine_similarity_normalized(
                    ref_embs[offset], stu_embs[offset]
                )
                results[idx] = SimilarityResult(
                    score=round(_clamp_01(raw_cos), 4),
                    raw_cosine=round(raw_cos, 4),
                    model_name=self._active_model_name,
                    is_valid=True,
                    note=(
                        "Semantic similarity indicates meaning closeness only; "
                        "it does not independently confirm factual correctness."
                    ),
                )

        return [r for r in results if r is not None]

    def compute_similarity_matrix(
        self,
        queries: Sequence[str],
        candidates: Sequence[str],
        batch_size: int = 32,
    ) -> np.ndarray:
        """Return a ``(len(queries), len(candidates))`` similarity matrix in ``[0, 1]``."""
        if not queries or not candidates:
            return np.zeros((len(queries), len(candidates)), dtype=np.float32)

        q_clean = [preprocess_for_semantic(q) for q in queries]
        c_clean = [preprocess_for_semantic(c) for c in candidates]
        all_embs = self.encode(q_clean + c_clean, batch_size=batch_size)
        q_embs = all_embs[: len(q_clean)]
        c_embs = all_embs[len(q_clean) :]

        # Embeddings are L2-normalized, so dot product equals cosine similarity
        matrix = np.matmul(q_embs, c_embs.T)
        # Zero out rows/cols for empty strings
        for i, q in enumerate(q_clean):
            if not q:
                matrix[i, :] = 0.0
        for j, c in enumerate(c_clean):
            if not c:
                matrix[:, j] = 0.0
        return np.clip(matrix, 0.0, 1.0).astype(np.float32)


_DEFAULT_ENGINE: Optional[SemanticSimilarityEngine] = None


def get_default_engine(
    model_name: str = DEFAULT_MODEL_NAME,
) -> SemanticSimilarityEngine:
    """Return a shared singleton SemanticSimilarityEngine instance."""
    global _DEFAULT_ENGINE
    if _DEFAULT_ENGINE is None or _DEFAULT_ENGINE.model_name != model_name:
        _DEFAULT_ENGINE = SemanticSimilarityEngine(model_name=model_name)
    return _DEFAULT_ENGINE


def compute_semantic_similarity(
    reference_text: Optional[str],
    student_text: Optional[str],
    engine: Optional[SemanticSimilarityEngine] = None,
) -> SimilarityResult:
    """Convenience function to compute similarity using the shared cached engine."""
    active_engine = engine or get_default_engine()
    return active_engine.compute_similarity(reference_text, student_text)
