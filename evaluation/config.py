"""Central configuration for the Phase 1 AI Answer Evaluation Engine.

All tunable model names, thresholds, scoring weights, and linguistic
resources are defined here so business-logic modules stay clean and
free of scattered magic numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Tuple

# Primary local open-source embedding model (no API key required)
DEFAULT_MODEL_NAME: str = "sentence-transformers/all-MiniLM-L6-v2"

# Optional fallback model if the primary model cannot be downloaded
FALLBACK_MODEL_NAME: str = "sentence-transformers/paraphrase-MiniLM-L3-v2"


@dataclass(frozen=True)
class KeywordConfig:
    """Thresholds and settings for transparent keyword analysis."""

    fuzzy_match_threshold: float = 0.84
    min_token_len_for_fuzzy: int = 4
    synonym_match_credit: float = 0.90
    variation_match_credit: float = 0.95
    partial_phrase_threshold: float = 0.65
    partial_phrase_credit: float = 0.60


@dataclass(frozen=True)
class ConceptConfig:
    """Configurable thresholds for concept-level semantic and lexical matching."""

    strong_semantic_threshold: float = 0.68
    partial_semantic_threshold: float = 0.58
    combined_present_threshold: float = 0.58
    combined_partial_threshold: float = 0.46
    # Stricter semantic thresholds when no distinguishing lexical/synonym token matches
    semantic_only_present_threshold: float = 0.76
    semantic_only_partial_threshold: float = 0.67
    semantic_weight: float = 0.62
    lexical_weight: float = 0.38
    alias_bonus: float = 0.04
    min_evidence_tokens: int = 2
    # Guard against marking a concept present from a single generic word overlap
    max_single_word_lexical_score: float = 0.30
    contradiction_penalty: float = 0.55

    def __post_init__(self) -> None:
        total = self.semantic_weight + self.lexical_weight
        if abs(total - 1.0) > 1e-6:
            raise ValueError(
                f"ConceptConfig weights must sum to 1.0, got {total:.4f}"
            )


@dataclass(frozen=True)
class ScoringConfig:
    """Configurable weights for rubric-based partial mark calculation.

    Each rubric criterion type maps to a transparent evidence blend.
    Criterion weights inside every profile sum to 1.0.
    """

    # Default blend for general/custom criteria without dedicated concepts
    general_weights: Dict[str, float] = field(
        default_factory=lambda: {
            "concept": 0.40,
            "semantic": 0.30,
            "keyword": 0.15,
            "depth": 0.15,
        }
    )
    # Blend for definition-style criteria
    definition_weights: Dict[str, float] = field(
        default_factory=lambda: {
            "concept": 0.45,
            "semantic": 0.35,
            "keyword": 0.10,
            "depth": 0.10,
        }
    )
    # Blend for explanation / working / mechanism criteria
    explanation_weights: Dict[str, float] = field(
        default_factory=lambda: {
            "concept": 0.35,
            "semantic": 0.30,
            "keyword": 0.10,
            "depth": 0.25,
        }
    )
    # Blend for "important concepts" / key points criteria
    concepts_weights: Dict[str, float] = field(
        default_factory=lambda: {
            "concept": 0.65,
            "semantic": 0.10,
            "keyword": 0.20,
            "depth": 0.05,
        }
    )
    # Blend for example / application criteria
    example_weights: Dict[str, float] = field(
        default_factory=lambda: {
            "concept": 0.30,
            "semantic": 0.20,
            "keyword": 0.10,
            "depth": 0.40,
        }
    )
    # Penalty multiplier when answer contains only keywords with no explanation
    keyword_only_penalty: float = 0.38
    # Penalty multiplier applied when direct contradiction is detected
    contradiction_penalty_multiplier: float = 0.40
    # Cap when semantic similarity is high but concept coverage is very low
    low_concept_cap_ratio: float = 0.35
    low_concept_threshold: float = 0.25
    # Damping multiplier when keyword coverage is zero and concept coverage is very low
    zero_keyword_low_concept_multiplier: float = 0.20
    # Minimum ratio of semantic similarity below which answer is treated as irrelevant
    irrelevance_semantic_threshold: float = 0.22
    irrelevance_concept_threshold: float = 0.20
    # Decimal precision for marks and percentages
    marks_decimal_places: int = 2
    percentage_decimal_places: int = 2
    # Default mark tolerance for human-vs-AI agreement metric (e.g., ±1.0 mark)
    agreement_tolerance_marks: float = 1.0


@dataclass(frozen=True)
class ReviewConfig:
    """Thresholds controlling evaluation confidence and manual-review flagging."""

    min_confidence: float = 0.55
    max_component_disagreement: float = 0.45
    min_answer_words: int = 3
    very_short_answer_words: int = 8
    high_similarity_low_concept_gap: float = 0.40
    high_keyword_low_semantic_gap: float = 0.45
    confidence_semantic_agreement_weight: float = 0.45
    confidence_evidence_weight: float = 0.35
    confidence_length_weight: float = 0.20


@dataclass(frozen=True)
class EngineConfig:
    """Top-level configuration bundle for the AI evaluation pipeline."""

    model_name: str = DEFAULT_MODEL_NAME
    fallback_model_name: str = FALLBACK_MODEL_NAME
    keyword: KeywordConfig = field(default_factory=KeywordConfig)
    concept: ConceptConfig = field(default_factory=ConceptConfig)
    scoring: ScoringConfig = field(default_factory=ScoringConfig)
    review: ReviewConfig = field(default_factory=ReviewConfig)


DEFAULT_STOPWORDS: FrozenSet[str] = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "been", "being", "by",
        "can", "could", "did", "do", "does", "for", "from", "had", "has",
        "have", "he", "her", "hers", "him", "his", "how", "i", "if", "in",
        "into", "is", "it", "its", "may", "me", "might", "more", "most",
        "must", "my", "of", "on", "or", "our", "ours", "shall", "she",
        "should", "so", "some", "such", "than", "that", "the", "their",
        "theirs", "them", "then", "there", "these", "they", "this", "those",
        "through", "to", "too", "under", "up", "us", "very", "was", "we",
        "were", "what", "when", "where", "which", "while", "who", "whom",
        "why", "will", "with", "would", "you", "your", "yours", "also",
        "about", "above", "after", "again", "against", "all", "am", "any",
        "because", "before", "below", "between", "both", "but", "during",
        "each", "few", "further", "here", "itself", "just", "only", "other",
        "out", "over", "own", "same", "until", "via", "well", "used", "using",
        "use", "help", "helps", "provide", "provides", "allow", "allows",
    }
)

NEGATION_TOKENS: FrozenSet[str] = frozenset(
    {
        "not", "no", "never", "none", "neither", "nor", "nothing", "nowhere",
        "cannot", "can't", "cannot", "don't", "doesn't", "didn't", "isn't",
        "aren't", "wasn't", "weren't", "won't", "wouldn't", "shouldn't",
        "couldn't", "hasn't", "haven't", "hadn't", "without", "lack", "lacks",
        "lacking", "absent", "unable", "fails", "fail", "false", "incorrect",
        "invalid", "opposite", "instead", "except", "unlike",
    }
)

# Common antonym pairs for lightweight contradiction detection
ANTONYM_PAIRS: Tuple[Tuple[str, str], ...] = (
    ("high-level", "low-level"),
    ("high", "low"),
    ("increase", "decrease"),
    ("increases", "decreases"),
    ("increasing", "decreasing"),
    ("fast", "slow"),
    ("faster", "slower"),
    ("compiled", "interpreted"),
    ("volatile", "non-volatile"),
    ("synchronous", "asynchronous"),
    ("lossy", "lossless"),
    ("mutable", "immutable"),
    ("static", "dynamic"),
    ("supervised", "unsupervised"),
    ("symmetric", "asymmetric"),
    ("public", "private"),
    ("secure", "insecure"),
    ("structured", "unstructured"),
    ("centralized", "decentralized"),
    ("sequential", "random"),
    ("linear", "non-linear"),
    ("directed", "undirected"),
    ("fifo", "lifo"),
    ("allow", "prevent"),
    ("allows", "prevents"),
    ("enable", "disable"),
    ("enables", "disables"),
    ("supports", "rejects"),
    ("true", "false"),
    ("valid", "invalid"),
    ("possible", "impossible"),
    ("always", "never"),
    ("sorted", "unsorted"),
    ("ordered", "unordered"),
)

# Reusable academic & computer-science synonym groups (transparent, domain-general)
SYNONYM_GROUPS: Tuple[Tuple[str, ...], ...] = (
    ("store", "storage", "saving", "save", "persist", "persistence", "keeping", "keep", "hold", "record", "storing"),
    ("retrieve", "retrieval", "fetch", "fetching", "access", "accessing", "query", "querying", "read", "reading", "extract", "retrieving", "obtain", "lookup"),
    ("security", "secure", "protection", "protect", "protecting", "safety", "safe", "safeguard", "authorization", "authentication", "access control", "privacy", "encryption", "secured"),
    ("manage", "management", "managing", "organize", "organization", "organizing", "control", "controlling", "handle", "handling", "administer", "administration", "maintain", "maintaining"),
    ("data", "information", "records", "facts"),
    ("software", "system", "application", "program", "tool", "platform"),
    ("fast", "quick", "rapid", "speedy", "high-speed", "efficient"),
    ("easy", "simple", "straightforward", "user-friendly", "readable", "understandable"),
    ("error", "mistake", "bug", "fault", "exception", "failure"),
    ("modify", "update", "change", "alter", "edit", "manipulate", "manipulation"),
    ("delete", "remove", "drop", "erase", "purge"),
    ("create", "build", "construct", "develop", "generate", "define", "make"),
    ("redundancy", "duplication", "duplicate", "repetition", "repeated"),
    ("consistency", "integrity", "accuracy", "reliability", "reliable", "correctness"),
    ("concurrency", "simultaneous", "parallel", "concurrent", "multi-user"),
    ("backup", "recovery", "restore", "restoration", "disaster recovery"),
    ("index", "indexing", "lookup structure"),
    ("memory", "ram", "main memory", "address space"),
    ("process", "task", "job", "execution", "thread"),
    ("schedule", "scheduling", "allocate", "allocation", "assign"),
    ("network", "communication", "connectivity", "link"),
    ("transmit", "send", "transfer", "forward", "deliver", "transmission"),
    ("encapsulation", "data hiding", "information hiding"),
    ("inheritance", "reuse", "reusability", "subclassing", "derives", "extends"),
    ("polymorphism", "multiple forms", "overloading", "overriding"),
    ("abstraction", "hiding complexity", "abstract"),
    ("complexity", "runtime", "time cost", "growth rate"),
    ("algorithm", "procedure", "method", "step-by-step"),
    ("high-level", "abstracted", "human-readable"),
    ("interpreted", "line-by-line", "interpreter"),
    ("portable", "platform-independent", "cross-platform"),
    ("scalability", "scalable", "scale"),
    ("flexible", "flexibility", "adaptable", "versatile"),
    ("example", "instance", "illustration", "e.g.", "such as", "like", "for example", "for instance"),
    ("advantage", "benefit", "merit", "pro", "strength"),
    ("disadvantage", "drawback", "limitation", "demerit", "con", "weakness"),
    ("function", "feature", "capability", "facility", "facilities", "characteristic", "property"),
    ("sorted", "ordered", "arranged", "ascending", "descending"),
    ("half", "fifty percent", "halving", "halves", "midpoint", "middle", "center"),
    ("logarithmic", "o(log n)", "log"),
    ("atomic", "indivisible", "single value", "single-valued"),
    ("rear", "back", "tail", "end"),
    ("front", "head", "first"),
    ("connection-oriented", "session-based", "handshake"),
    ("connectionless", "without handshakes", "stateless"),
    ("reliable", "dependable", "guaranteed", "error-free"),
    ("unreliable", "best-effort", "no guarantees"),
    ("latency", "delay", "lag"),
    ("encryption", "cryptography", "cipher", "scrambling", "encode"),
    ("decryption", "decoding", "restoring", "unscrambling"),
    ("secret", "confidential", "private"),
    ("overhead", "cost", "extra delay", "heavy"),
    ("lightweight", "low overhead", "small", "compact"),
    ("anomalies", "inconsistencies", "faults", "defects"),
    ("split", "decompose", "separate", "breaking", "divide"),
    ("table", "relation", "schema"),
)

# Discourse markers indicating the student included an example / practical illustration
EXAMPLE_MARKERS: Tuple[str, ...] = (
    "for example",
    "for instance",
    "such as",
    "e.g.",
    "e.g",
    "like ",
    "including ",
    "example:",
    "examples include",
    "consider a",
    "consider an",
    "suppose",
    "in practice",
    "real-world",
    "real world",
    "case of",
    "commonly used",
    "popular examples",
    "include ",
)

# Known technical database/CS example nouns (domain-general helper signal)
GENERIC_EXAMPLE_INDICATORS: Tuple[str, ...] = (
    "mysql", "postgresql", "postgres", "oracle", "mongodb", "sqlite", "sql server",
    "python", "java", "c++", "javascript", "linux", "windows", "ubuntu", "macos",
    "tcp", "udp", "http", "https", "ip", "dns", "aws", "git", "docker",
    "array", "linked list", "binary tree", "hash table", "quicksort", "mergesort",
    "banking", "hospital", "university", "college", "library", "e-commerce",
    "amazon", "student table", "employee table", "customer", "atm", "airline",
    "booking", "inventory", "payroll", "school",
)


def build_synonym_lookup() -> Dict[str, FrozenSet[str]]:
    """Expand SYNONYM_GROUPS into a symmetric lookup map."""
    mapping: Dict[str, set] = {}
    for group in SYNONYM_GROUPS:
        normalized_group = {term.strip().lower() for term in group if term.strip()}
        for term in normalized_group:
            mapping.setdefault(term, set()).update(normalized_group)
    return {k: frozenset(v) for k, v in mapping.items()}


SYNONYM_LOOKUP: Dict[str, FrozenSet[str]] = build_synonym_lookup()
