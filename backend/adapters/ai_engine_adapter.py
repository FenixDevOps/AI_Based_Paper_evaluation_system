"""Adapter wrapping the existing Phase 1 AI Evaluation Engine without modifying it.

Reuses ``evaluation.evaluation_engine.evaluate_answer`` and
``evaluation.semantic_similarity.SemanticSimilarityEngine``.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional, Sequence, Union

from backend.config import get_settings
from evaluation.evaluation_engine import evaluate_answer
from evaluation.marks_calculation import RubricValidationError
from evaluation.semantic_similarity import SemanticModelError, SemanticSimilarityEngine

logger = logging.getLogger(__name__)

_SHARED_AI_ENGINE: Optional[SemanticSimilarityEngine] = None


class AIEngineAdapterError(RuntimeError):
    """Raised when the underlying Phase 1 AI evaluation engine fails."""


def get_shared_ai_engine() -> SemanticSimilarityEngine:
    """Return a cached singleton instance of Phase 1 SemanticSimilarityEngine."""
    global _SHARED_AI_ENGINE
    settings = get_settings()
    if _SHARED_AI_ENGINE is None or _SHARED_AI_ENGINE.model_name != settings.ai_model_name:
        logger.info("Creating shared Phase 1 SemanticSimilarityEngine (%s)", settings.ai_model_name)
        _SHARED_AI_ENGINE = SemanticSimilarityEngine(model_name=settings.ai_model_name)
    return _SHARED_AI_ENGINE


def evaluate_question_answer(
    *,
    question_text: str,
    reference_answer: str,
    student_answer: Optional[str],
    rubric: Dict[str, Union[int, float]],
    max_marks: float,
    keywords: Optional[Sequence[str]] = None,
    concepts: Optional[Sequence[object]] = None,
) -> Dict[str, object]:
    """Call Phase 1 ``evaluate_answer`` and strictly validate returned mark bounds."""
    try:
        engine = get_shared_ai_engine()
        result = evaluate_answer(
            question=question_text,
            reference_answer=reference_answer,
            student_answer=student_answer if student_answer is not None else "",
            rubric=rubric,
            max_marks=max_marks,
            concepts=concepts if concepts else None,
            keywords=keywords if keywords else None,
            engine=engine,
        )
    except (RubricValidationError, SemanticModelError, ValueError, TypeError) as exc:
        logger.error("Phase 1 AI engine adapter error: %s", exc)
        raise AIEngineAdapterError(str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected AI evaluation error")
        raise AIEngineAdapterError(f"Unexpected AI engine failure: {exc}") from exc

    # Defensive mark-bounds verification
    raw_marks = result.get("total_marks")
    if raw_marks is None or not isinstance(raw_marks, (int, float)):
        raise AIEngineAdapterError("AI engine returned invalid total_marks value.")
    clamped = round(max(0.0, min(float(max_marks), float(raw_marks))), 2)
    result["total_marks"] = clamped
    result["maximum_marks"] = round(float(max_marks), 2)
    result["percentage"] = round((clamped / float(max_marks)) * 100.0, 2) if max_marks > 0 else 0.0

    # Ensure feedback is always a clean list of strings
    fb = result.get("feedback", [])
    result["feedback"] = [str(m) for m in fb] if isinstance(fb, list) else [str(fb)]

    return result
