"""Text preprocessing module for the AI Answer Evaluation Engine.

Provides dual-representation preprocessing:
1. Lightly normalized text for semantic embedding models (preserving sentence
   structure, punctuation meaning, numbers, and technical expressions).
2. Cleaned tokens and content tokens for keyword, concept, and lexical analysis
   (preserving technical terminology, math expressions, and optional negations).
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from evaluation.config import DEFAULT_STOPWORDS, NEGATION_TOKENS

logger = logging.getLogger(__name__)

# Attempt to use NLTK resources when available, falling back cleanly offline.
try:
    import nltk
    from nltk.corpus import stopwords as nltk_stopwords
    from nltk.stem import PorterStemmer
    from nltk.tokenize import sent_tokenize as nltk_sent_tokenize

    _HAS_NLTK = True
except ImportError:  # pragma: no cover - optional fallback
    nltk = None  # type: ignore
    nltk_stopwords = None  # type: ignore
    PorterStemmer = None  # type: ignore
    nltk_sent_tokenize = None  # type: ignore
    _HAS_NLTK = False

_STOPWORDS_CACHE: Optional[Set[str]] = None
_STEMMER_CACHE: Optional[object] = None
_PUNKT_CHECKED: bool = False
_HAS_PUNKT: bool = False

# Technical tokens / math expressions to preserve intact during tokenization
_TECH_TOKEN_PATTERN = re.compile(
    r"""
    (?:[a-zA-Z]\s*\(\s*[^()]{1,20}\s*\))        # Big-O & short func calls: O(n log n), O(n^2), f(x)
    | (?:[a-zA-Z0-9_]+\+\+|[a-zA-Z0-9_]+\#)     # C++, C#, F#
    | (?:[a-zA-Z0-9]+(?:[./-][a-zA-Z0-9]+)+)     # TCP/IP, SQL-92, node.js, high-level, 3.14, B-tree, UTF-8
    | (?:<=|>=|!=|==|->|=>|<-|<|>|=|\+|-|\*|/|\^|%)  # Math/comparison operators
    | (?:[a-zA-Z0-9_]+)                          # Words, alphanumeric (2NF, CO2, v2), numbers
    """,
    re.VERBOSE,
)

_UNICODE_REPLACEMENTS: Dict[str, str] = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2212": "-",
    "\u00a0": " ",
    "\u200b": "",
    "\u2026": "...",
    "\u00d7": "*",
    "\u00f7": "/",
    "\u2264": "<=",
    "\u2265": ">=",
    "\u2260": "!=",
    "\u2192": "->",
    "\u21d2": "=>",
    "\u221a": "sqrt",
    "\u03c0": "pi",
    "\u03b1": "alpha",
    "\u03b2": "beta",
    "\u03b8": "theta",
    "\u03bb": "lambda",
    "\u03c3": "sigma",
    "\u03a3": "sum",
}

_ABBREVIATIONS: Tuple[str, ...] = (
    "e.g.", "i.e.", "etc.", "vs.", "dr.", "mr.", "mrs.", "ms.", "prof.", "fig.", "no.",
)

# Characters to strip (decorative symbols, emojis, box chars) while keeping
# punctuation and math/technical characters: + - * / ^ = < > % # . , ; : ? ! ( ) [ ] { } _ ' " & @
_UNWANTED_CHARS_PATTERN = re.compile(
    r"[^\w\s\.\,\;\:\?\!\-\+\*\/\^\=\<\>\%\#\(\)\[\]\{\}\'\"\&\@\|\\]"
)

_MULTI_SPACE_PATTERN = re.compile(r"\s+")
_SPACE_BEFORE_PUNCT_PATTERN = re.compile(r"\s+([,.;:?!])")
_REPEATED_PUNCT_PATTERN = re.compile(r"([!?,;:])\1+")
_LONG_ELLIPSIS_PATTERN = re.compile(r"\.{4,}")
_DOUBLE_DOT_PATTERN = re.compile(r"(?<!\.)\.\.(?!\.)")
_CONTRACTION_PATTERN = re.compile(r"\b(can't|won't|don't|doesn't|didn't|isn't|aren't|wasn't|weren't|shouldn't|wouldn't|couldn't|hasn't|haven't|hadn't|it's|that's|what's|there's)\b", re.IGNORECASE)

_CONTRACTIONS: Dict[str, str] = {
    "can't": "cannot",
    "won't": "will not",
    "don't": "do not",
    "doesn't": "does not",
    "didn't": "did not",
    "isn't": "is not",
    "aren't": "are not",
    "wasn't": "was not",
    "weren't": "were not",
    "shouldn't": "should not",
    "wouldn't": "would not",
    "couldn't": "could not",
    "hasn't": "has not",
    "haven't": "have not",
    "hadn't": "had not",
    "it's": "it is",
    "that's": "that is",
    "what's": "what is",
    "there's": "there is",
}

_MATH_OPS: Set[str] = {
    "+", "-", "*", "/", "^", "=", "<", ">", "<=", ">=", "!=", "==", "%", "->", "=>", "<-"
}


def _ensure_punkt() -> bool:
    """Check whether NLTK sentence tokenizer data is locally available."""
    global _PUNKT_CHECKED, _HAS_PUNKT
    if _PUNKT_CHECKED:
        return _HAS_PUNKT
    _PUNKT_CHECKED = True
    if not _HAS_NLTK:
        return False
    for resource in ("tokenizers/punkt_tab", "tokenizers/punkt"):
        try:
            nltk.data.find(resource)
            _HAS_PUNKT = True
            return True
        except (LookupError, OSError):
            continue
    return False


def get_stopwords(preserve_negations: bool = True) -> Set[str]:
    """Return English stopwords, optionally preserving negation words."""
    global _STOPWORDS_CACHE
    if _STOPWORDS_CACHE is None:
        words = set(DEFAULT_STOPWORDS)
        if _HAS_NLTK and nltk_stopwords is not None:
            try:
                words.update(nltk_stopwords.words("english"))
            except (LookupError, OSError):
                pass
        _STOPWORDS_CACHE = words

    if preserve_negations:
        return _STOPWORDS_CACHE - NEGATION_TOKENS
    return set(_STOPWORDS_CACHE)


def stem_token(token: str) -> str:
    """Normalize a token to its stem while leaving technical symbols intact."""
    global _STEMMER_CACHE
    if not token:
        return ""
    lower = token.lower().strip()
    # Do not stem math expressions, acronyms, numbers, or short words
    if (
        len(lower) <= 3
        or any(ch in lower for ch in "+#/*=^<>()[]")
        or any(ch.isdigit() for ch in lower)
    ):
        return lower

    if _HAS_NLTK and PorterStemmer is not None:
        if _STEMMER_CACHE is None:
            _STEMMER_CACHE = PorterStemmer()
        try:
            return str(_STEMMER_CACHE.stem(lower))
        except Exception:  # pragma: no cover - defensive
            pass

    # Lightweight deterministic fallback suffix normalization
    for suffix in ("ation", "ition", "ments", "ment", "ness", "ings", "ing", "ies", "ied", "ers", "ed", "es", "s"):
        if lower.endswith(suffix) and len(lower) - len(suffix) >= 3:
            if suffix in ("ies", "ied"):
                return lower[:-len(suffix)] + "y"
            return lower[:-len(suffix)]
    return lower


@dataclass
class PreprocessedText:
    """Structured output holding both semantic and lexical representations."""

    original_text: str
    semantic_text: str
    normalized_lower: str
    keyword_text: str
    sentences: List[str] = field(default_factory=list)
    tokens: List[str] = field(default_factory=list)
    content_tokens: List[str] = field(default_factory=list)
    stemmed_tokens: List[str] = field(default_factory=list)
    negation_tokens: List[str] = field(default_factory=list)
    word_count: int = 0
    is_empty: bool = True

    def to_dict(self) -> Dict[str, object]:
        """Serialize preprocessed output into a JSON-friendly dictionary."""
        return {
            "original_text": self.original_text,
            "semantic_text": self.semantic_text,
            "normalized_lower": self.normalized_lower,
            "keyword_text": self.keyword_text,
            "sentences": self.sentences,
            "tokens": self.tokens,
            "content_tokens": self.content_tokens,
            "stemmed_tokens": self.stemmed_tokens,
            "negation_tokens": self.negation_tokens,
            "word_count": self.word_count,
            "is_empty": self.is_empty,
        }


def _safe_text(text: Optional[str]) -> str:
    """Convert None safely to empty string; validate unsupported types."""
    if text is None:
        return ""
    if not isinstance(text, str):
        raise TypeError(f"Expected text as str or None, got {type(text).__name__}")
    return text


def normalize_unicode(text: str) -> str:
    """Normalize unicode typography (smart quotes, dashes, math symbols)."""
    normalized = unicodedata.normalize("NFKC", text)
    for src, dst in _UNICODE_REPLACEMENTS.items():
        if src in normalized:
            normalized = normalized.replace(src, dst)
    return normalized


def normalize_whitespace(text: str) -> str:
    """Collapse repeated whitespace and trim edges."""
    if not text:
        return ""
    return _MULTI_SPACE_PATTERN.sub(" ", text).strip()


def normalize_punctuation(text: str) -> str:
    """Normalize repeated punctuation and spacing around punctuation."""
    if not text:
        return ""
    cleaned = _REPEATED_PUNCT_PATTERN.sub(r"\1", text)
    cleaned = _LONG_ELLIPSIS_PATTERN.sub("...", cleaned)
    cleaned = _DOUBLE_DOT_PATTERN.sub(".", cleaned)
    cleaned = _SPACE_BEFORE_PUNCT_PATTERN.sub(r"\1", cleaned)
    # Normalize spaced ellipsis/dots
    cleaned = re.sub(r"\s+\.\.\.", "...", cleaned)
    return normalize_whitespace(cleaned)


def clean_special_characters(text: str) -> str:
    """Remove unwanted decorative characters while preserving math and tech terms."""
    if not text:
        return ""
    cleaned = _UNWANTED_CHARS_PATTERN.sub(" ", text)
    return normalize_whitespace(cleaned)


def expand_contractions(text: str) -> str:
    """Expand common English contractions so negations are explicitly visible."""
    def _replace(match: re.Match[str]) -> str:
        word = match.group(0)
        expanded = _CONTRACTIONS.get(word.lower(), word)
        if word[0].isupper():
            return expanded.capitalize()
        return expanded

    return _CONTRACTION_PATTERN.sub(_replace, text)


def split_sentences(text: Optional[str]) -> List[str]:
    """Split text into clean sentences while protecting abbreviations and decimals."""
    safe = normalize_whitespace(normalize_unicode(_safe_text(text)))
    if not safe:
        return []

    if _ensure_punkt() and nltk_sent_tokenize is not None:
        try:
            parts = [normalize_whitespace(s) for s in nltk_sent_tokenize(safe)]
            parts = [p for p in parts if p]
            # Merge segments accidentally split right after common abbreviations (e.g., "e.g.", "i.e.")
            merged: List[str] = []
            for part in parts:
                if merged and any(merged[-1].lower().endswith(abbr) for abbr in _ABBREVIATIONS):
                    merged[-1] = f"{merged[-1]} {part}"
                else:
                    merged.append(part)
            return merged
        except Exception as exc:  # pragma: no cover - defensive fallback
            logger.debug("NLTK sent_tokenize failed, using regex fallback: %s", exc)

    # Protect common abbreviations and decimal numbers before regex split
    protected = safe
    placeholders: Dict[str, str] = {}
    for idx, abbr in enumerate(_ABBREVIATIONS):
        token = f"__ABBR{idx}__"
        pattern = re.compile(re.escape(abbr), re.IGNORECASE)
        if pattern.search(protected):
            placeholders[token] = abbr
            protected = pattern.sub(token, protected)

    # Split on sentence-ending punctuation followed by whitespace or newline
    raw_sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"\'\(\[]|\Z)|[\r\n]+", protected)
    sentences: List[str] = []
    for raw in raw_sentences:
        restored = raw
        for token, abbr in placeholders.items():
            restored = restored.replace(token, abbr)
        restored = normalize_whitespace(restored)
        if restored:
            sentences.append(restored)
    return sentences if sentences else [safe]


def tokenize_text(text: Optional[str], lowercase: bool = True) -> List[str]:
    """Tokenize text while preserving mathematical expressions and technical terms."""
    safe = normalize_unicode(_safe_text(text))
    if not safe.strip():
        return []
    safe = expand_contractions(safe)
    safe = clean_special_characters(safe)
    tokens = _TECH_TOKEN_PATTERN.findall(safe)
    result: List[str] = []
    for tok in tokens:
        cleaned = tok.strip()
        if not cleaned:
            continue
        # Compress internal whitespace in Big-O expressions like "O( n log n )" -> "O(n log n)"
        if "(" in cleaned and ")" in cleaned:
            cleaned = re.sub(r"\(\s+", "(", cleaned)
            cleaned = re.sub(r"\s+\)", ")", cleaned)
            cleaned = re.sub(r"\s+", " ", cleaned)
        result.append(cleaned.lower() if lowercase else cleaned)
    return result


def remove_stopwords(
    tokens: List[str],
    preserve_negations: bool = True,
    preserve_operators: bool = True,
) -> List[str]:
    """Filter stopwords while preserving technical terms, numbers, and optional negations."""
    stops = get_stopwords(preserve_negations=preserve_negations)
    filtered: List[str] = []
    for tok in tokens:
        low = tok.lower()
        if preserve_operators and low in _MATH_OPS:
            filtered.append(low)
            continue
        # Keep numbers, alphanumeric identifiers, and technical tokens unconditionally
        if any(ch.isdigit() for ch in low) or any(ch in low for ch in "+#/*^()"):
            filtered.append(low)
            continue
        if low in stops:
            continue
        if len(low) == 1 and not low.isalnum():
            continue
        filtered.append(low)
    return filtered


def preprocess_for_semantic(text: Optional[str]) -> str:
    """Return lightly normalized text suited for transformer semantic embeddings.

    Preserves sentence flow, punctuation semantics, acronyms, numbers, and
    mathematical expressions without stopword removal or stemming.
    """
    raw = _safe_text(text)
    if not raw.strip():
        return ""
    cleaned = normalize_unicode(raw)
    cleaned = clean_special_characters(cleaned)
    cleaned = normalize_punctuation(cleaned)
    return cleaned


def preprocess_for_keywords(text: Optional[str], preserve_negations: bool = True) -> List[str]:
    """Return cleaned content tokens suited for keyword and lexical analysis."""
    raw = _safe_text(text)
    if not raw.strip():
        return []
    tokens = tokenize_text(raw, lowercase=True)
    return remove_stopwords(tokens, preserve_negations=preserve_negations)


def preprocess_text(
    text: Optional[str],
    preserve_negations: bool = True,
) -> PreprocessedText:
    """Run full dual-representation preprocessing on an input text string.

    Args:
        text: Raw input text (student answer, reference answer, or question).
            ``None`` and empty strings are handled safely.
        preserve_negations: Whether negation words are kept in ``content_tokens``.

    Returns:
        A ``PreprocessedText`` object containing both lightly normalized
        semantic input and cleaned lexical/keyword tokens.
    """
    original = _safe_text(text)
    semantic_text = preprocess_for_semantic(original)

    if not semantic_text:
        return PreprocessedText(
            original_text=original,
            semantic_text="",
            normalized_lower="",
            keyword_text="",
            sentences=[],
            tokens=[],
            content_tokens=[],
            stemmed_tokens=[],
            negation_tokens=[],
            word_count=0,
            is_empty=True,
        )

    normalized_lower = expand_contractions(semantic_text).lower()
    sentences = split_sentences(semantic_text)
    tokens = tokenize_text(original, lowercase=True)
    content_tokens = remove_stopwords(tokens, preserve_negations=preserve_negations)
    stemmed_tokens = [stem_token(tok) for tok in content_tokens]
    negations = [tok for tok in tokens if tok in NEGATION_TOKENS]
    # Word count excludes standalone math operators
    word_count = sum(1 for tok in tokens if tok not in _MATH_OPS)

    return PreprocessedText(
        original_text=original,
        semantic_text=semantic_text,
        normalized_lower=normalized_lower,
        keyword_text=" ".join(content_tokens),
        sentences=sentences,
        tokens=tokens,
        content_tokens=content_tokens,
        stemmed_tokens=stemmed_tokens,
        negation_tokens=negations,
        word_count=word_count,
        is_empty=False,
    )
