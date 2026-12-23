"""AI-Based Intelligent Answer Sheet Evaluation Engine (Phase 1)."""

from evaluation.config import (
    ConceptConfig,
    DEFAULT_MODEL_NAME,
    EngineConfig,
    KeywordConfig,
    ReviewConfig,
    ScoringConfig,
)
from evaluation.concept_analysis import ConceptDefinition, evaluate_concepts
from evaluation.evaluation_engine import evaluate_answer
from evaluation.feedback_generator import generate_feedback
from evaluation.keyword_analysis import analyze_keywords
from evaluation.marks_calculation import RubricValidationError, calculate_marks
from evaluation.preprocessing import PreprocessedText, preprocess_text
from evaluation.semantic_similarity import (
    SemanticModelError,
    SemanticSimilarityEngine,
    compute_semantic_similarity,
)

__version__ = "1.0.0"

__all__ = [
    "ConceptConfig",
    "ConceptDefinition",
    "DEFAULT_MODEL_NAME",
    "EngineConfig",
    "KeywordConfig",
    "PreprocessedText",
    "ReviewConfig",
    "RubricValidationError",
    "ScoringConfig",
    "SemanticModelError",
    "SemanticSimilarityEngine",
    "analyze_keywords",
    "calculate_marks",
    "compute_semantic_similarity",
    "evaluate_answer",
    "evaluate_concepts",
    "generate_feedback",
    "preprocess_text",
]
