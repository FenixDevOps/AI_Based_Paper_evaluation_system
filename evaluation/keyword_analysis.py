"""Transparent keyword analysis module for the AI Answer Evaluation Engine.

Supports:
- Exact phrase matching
- Stem/morphological variation matching
- Domain-general and teacher-supplied synonym matching
- Multi-word technical concept matching within sentence proximity
- Minor typo / fuzzy matching
- Duplicate-safe coverage calculation and match-evidence reporting
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Dict, FrozenSet, List, Optional, Sequence, Set, Tuple

from evaluation.config import KeywordConfig, SYNONYM_LOOKUP
from evaluation.preprocessing import (
    PreprocessedText,
    preprocess_text,
    stem_token,
    tokenize_text,
)


@dataclass(frozen=True)
class KeywordMatchDetail:
    """Evidence and explanation for a single keyword check."""

    keyword: str
    status: str  # "present" or "missing"
    match_type: str  # "exact", "variation", "synonym", "fuzzy", "none"
    credit: float
    evidence: str
    explanation: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "keyword": self.keyword,
            "status": self.status,
            "match_type": self.match_type,
            "credit": round(self.credit, 4),
            "evidence": self.evidence,
            "explanation": self.explanation,
        }


@dataclass
class KeywordAnalysisResult:
    """Aggregate result returned by keyword analysis."""

    matched_keywords: List[str] = field(default_factory=list)
    missing_keywords: List[str] = field(default_factory=list)
    duplicate_keywords_ignored: List[str] = field(default_factory=list)
    coverage: float = 0.0
    weighted_coverage: float = 0.0
    total_unique_keywords: int = 0
    is_keyword_only_style: bool = False
    details: List[KeywordMatchDetail] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "matched_keywords": self.matched_keywords,
            "missing_keywords": self.missing_keywords,
            "duplicate_keywords_ignored": self.duplicate_keywords_ignored,
            "coverage": round(self.coverage, 4),
            "weighted_coverage": round(self.weighted_coverage, 4),
            "total_unique_keywords": self.total_unique_keywords,
            "is_keyword_only_style": self.is_keyword_only_style,
            "details": [d.to_dict() for d in self.details],
        }


def _deduplicate_keywords(keywords: Sequence[str]) -> Tuple[List[str], List[str]]:
    """Deduplicate keywords case-insensitively while preserving display text."""
    seen: Set[str] = set()
    unique: List[str] = []
    duplicates: List[str] = []
    for raw in keywords:
        if not isinstance(raw, str):
            continue
        display = re.sub(r"\s+", " ", raw).strip()
        if not display:
            continue
        key = display.lower()
        if key in seen:
            duplicates.append(display)
        else:
            seen.add(key)
            unique.append(display)
    return unique, duplicates


def _build_synonym_map(
    custom_synonyms: Optional[Dict[str, Sequence[str]]] = None,
) -> Dict[str, FrozenSet[str]]:
    """Merge default synonym lookup with optional teacher-supplied synonyms."""
    if not custom_synonyms:
        return SYNONYM_LOOKUP

    merged: Dict[str, Set[str]] = {k: set(v) for k, v in SYNONYM_LOOKUP.items()}
    for term, syns in custom_synonyms.items():
        group = {term.strip().lower()} | {
            s.strip().lower() for s in syns if isinstance(s, str) and s.strip()
        }
        for member in group:
            merged.setdefault(member, set()).update(group)
    return {k: frozenset(v) for k, v in merged.items()}


def _token_matches_target(
    target_tok: str,
    target_stem: str,
    candidate_tokens: List[str],
    candidate_stems: List[str],
    synonym_map: Dict[str, FrozenSet[str]],
    config: KeywordConfig,
) -> Optional[Tuple[str, str, float]]:
    """Check whether a single target token matches any candidate token.

    Returns ``(match_type, matched_token, credit)`` or ``None``.
    """
    # 1. Exact token match
    for ctok in candidate_tokens:
        if ctok == target_tok:
            return ("exact", ctok, 1.0)

    # 2. Stem / morphological variation match
    if len(target_stem) >= 3:
        for ctok, cstem in zip(candidate_tokens, candidate_stems):
            if cstem == target_stem:
                return ("variation", ctok, config.variation_match_credit)

    # 3. Synonym match (exact synonym or stem of synonym)
    synonyms = synonym_map.get(target_tok, frozenset())
    if not synonyms and target_stem in synonym_map:
        synonyms = synonym_map[target_stem]

    if synonyms:
        syn_stems = {stem_token(s) for s in synonyms if " " not in s}
        syn_single = {s for s in synonyms if " " not in s}
        for ctok, cstem in zip(candidate_tokens, candidate_stems):
            if ctok in syn_single or (len(cstem) >= 3 and cstem in syn_stems):
                return ("synonym", ctok, config.synonym_match_credit)

    # 4. Fuzzy typo tolerance for longer tokens
    if len(target_tok) >= config.min_token_len_for_fuzzy:
        best_ratio = 0.0
        best_tok = ""
        for ctok in candidate_tokens:
            if len(ctok) < config.min_token_len_for_fuzzy:
                continue
            ratio = SequenceMatcher(None, target_tok, ctok).ratio()
            if ratio >= config.fuzzy_match_threshold and ratio > best_ratio:
                best_ratio = ratio
                best_tok = ctok
        if best_tok:
            return ("fuzzy", best_tok, round(best_ratio * 0.90, 4))

    return None


def _match_multiword_synonym_phrase(
    target_tok: str,
    sentence_lower: str,
    synonym_map: Dict[str, FrozenSet[str]],
    config: KeywordConfig,
) -> Optional[Tuple[str, str, float]]:
    """Match multi-word synonyms such as 'access control' for 'security'."""
    synonyms = synonym_map.get(target_tok, frozenset())
    for syn in synonyms:
        if " " not in syn:
            continue
        pattern = re.compile(r"\b" + re.escape(syn) + r"\b", re.IGNORECASE)
        if pattern.search(sentence_lower):
            return ("synonym", syn, config.synonym_match_credit)
    return None


def _detect_keyword_only_style(
    preprocessed: PreprocessedText,
    reference_word_count: Optional[int] = None,
) -> bool:
    """Detect answers written mainly as a list of keywords without explanation."""
    if preprocessed.is_empty:
        return False

    # Short factual answers whose reference itself is a brief list (e.g. "enqueue and dequeue")
    # should not be penalized as keyword-only style.
    if reference_word_count is not None and reference_word_count <= 7:
        return False

    text = preprocessed.normalized_lower
    tokens = preprocessed.tokens
    if not tokens:
        return False

    # Multi-sentence prose answers are NOT bare keyword lists.
    sentences = [s for s in preprocessed.sentences if s.strip()]
    if len(sentences) >= 2:
        avg_words_per_sent = preprocessed.word_count / len(sentences)
        if avg_words_per_sent >= 6.0 and "." in text:
            return False

    # Indicators of actual sentence/explanatory structure
    explanatory_verbs = {
        "is", "are", "was", "were", "be", "means", "refers", "helps", "used",
        "provides", "allows", "enables", "stores", "retrieves", "manages",
        "protects", "ensures", "supports", "converts", "works", "performs",
        "organizes", "handles", "executes", "consists", "contains", "prevents",
        "reduces", "maintains", "defines", "because", "therefore", "when",
        "where", "which", "that", "through", "such", "example",
        "describe", "explain", "compare", "protect", "extend", "extends",
        "show", "shows", "require", "requires", "achieve", "achieves",
        "follow", "follows", "operate", "operates", "run", "runs", "take",
        "takes", "split", "splits", "remove", "removes", "store", "save",
        "saves", "fetch", "add", "adds", "delete", "deletes", "send", "sends",
        "receive", "keep", "keeps", "check", "checks", "narrow", "narrows",
        "consider", "include", "includes", "represent", "represents",
        "depend", "depends", "restrict", "restricts", "guarantee", "guarantees",
        "avoid", "avoids", "hide", "hides", "reuse", "reuses", "share", "shares",
        "divide", "divides", "discard", "discards", "encrypt", "encrypts",
        "decrypt", "decrypts", "eliminate", "eliminates", "minimize", "minimizes",
        "improve", "improves", "use", "uses", "test", "tests", "apply", "applies",
    }
    verb_count = sum(1 for t in tokens if t in explanatory_verbs)
    comma_count = text.count(",") + text.count(";") + text.count("\n")

    # Single short bare phrase (e.g. "data storage, security, retrieval")
    if len(preprocessed.content_tokens) >= 2 and verb_count == 0:
        return True

    # Comma-separated list with minimal grammatical glue
    if comma_count >= 2 and verb_count <= 1 and len(tokens) <= 25:
        stop_like_ratio = (len(tokens) - len(preprocessed.content_tokens)) / max(
            1, len(tokens)
        )
        if stop_like_ratio < 0.18:
            return True

    return False


def _match_single_keyword(
    keyword: str,
    kw_tokens: List[str],
    shared_modifiers: Set[str],
    preprocessed: PreprocessedText,
    sentence_preps: List[PreprocessedText],
    synonym_map: Dict[str, FrozenSet[str]],
    config: KeywordConfig,
) -> KeywordMatchDetail:
    """Evaluate a single deduplicated keyword against the student answer."""
    kw_lower = keyword.lower()
    # 1. Exact phrase match in normalized lower text (word-boundary safe)
    escaped = re.escape(kw_lower)
    pattern = re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE)
    if pattern.search(preprocessed.normalized_lower):
        evidence_sent = next(
            (s.semantic_text for s in sentence_preps if pattern.search(s.normalized_lower)),
            keyword,
        )
        return KeywordMatchDetail(
            keyword=keyword,
            status="present",
            match_type="exact",
            credit=1.0,
            evidence=evidence_sent,
            explanation=f"Exact match found for '{keyword}'.",
        )

    # Also check exact phrase match inside any synonym of the whole keyword
    whole_syns = synonym_map.get(kw_lower, frozenset())
    for syn in whole_syns:
        if syn == kw_lower:
            continue
        syn_pat = re.compile(rf"(?<!\w){re.escape(syn)}(?!\w)", re.IGNORECASE)
        if syn_pat.search(preprocessed.normalized_lower):
            evidence_sent = next(
                (s.semantic_text for s in sentence_preps if syn_pat.search(s.normalized_lower)),
                syn,
            )
            return KeywordMatchDetail(
                keyword=keyword,
                status="present",
                match_type="synonym",
                credit=config.synonym_match_credit,
                evidence=evidence_sent,
                explanation=f"Matched synonym phrase '{syn}' for '{keyword}'.",
            )

    if not kw_tokens:
        kw_tokens = tokenize_text(keyword, lowercase=True)
    if not kw_tokens:
        return KeywordMatchDetail(
            keyword=keyword,
            status="missing",
            match_type="none",
            credit=0.0,
            evidence="",
            explanation=f"Keyword '{keyword}' could not be tokenized.",
        )

    kw_stems = [stem_token(t) for t in kw_tokens]
    distinct_indices = [
        i for i, t in enumerate(kw_tokens) if t not in shared_modifiers
    ]
    # Ensure at least one distinguishing token exists
    if not distinct_indices:
        distinct_indices = list(range(len(kw_tokens)))

    # 2. Check sentence-by-sentence so multi-word terms stay cohesive
    best_detail: Optional[KeywordMatchDetail] = None
    best_rank = (-1, 0.0)
    priority = {"exact": 4, "variation": 3, "synonym": 2, "fuzzy": 1, "none": 0}

    for sp in sentence_preps:
        if sp.is_empty:
            continue
        matched_parts: List[Tuple[str, str, str, float]] = []
        missing_distinct = False

        for idx, (ktok, kstem) in enumerate(zip(kw_tokens, kw_stems)):
            match = _token_matches_target(
                target_tok=ktok,
                target_stem=kstem,
                candidate_tokens=sp.tokens,
                candidate_stems=[stem_token(t) for t in sp.tokens],
                synonym_map=synonym_map,
                config=config,
            )
            if match is None:
                match = _match_multiword_synonym_phrase(
                    ktok, sp.normalized_lower, synonym_map, config
                )
            if match is not None:
                mtype, mtok, mcredit = match
                matched_parts.append((ktok, mtype, mtok, mcredit))
            elif idx in distinct_indices:
                missing_distinct = True

        # Require every distinguishing token to match in the sentence
        if missing_distinct:
            continue

        # Also require all tokens for multi-word keywords (e.g. "data security"
        # must match both a data-like token and a security-like token)
        if len(kw_tokens) > 1 and len(matched_parts) < len(kw_tokens):
            continue

        avg_credit = sum(p[3] for p in matched_parts) / len(matched_parts)
        # Overall match type is the weakest link among matched parts
        weakest_type = min(
            (p[1] for p in matched_parts),
            key=lambda mt: priority.get(mt, 0),
        )
        rank = (priority.get(weakest_type, 0), avg_credit)
        if rank > best_rank:
            best_rank = rank
            matched_summary = ", ".join(
                f"'{orig}'->'{found}' ({mtype})"
                for orig, mtype, found, _ in matched_parts
            )
            best_detail = KeywordMatchDetail(
                keyword=keyword,
                status="present",
                match_type=weakest_type,
                credit=round(avg_credit, 4),
                evidence=sp.semantic_text,
                explanation=f"Matched within sentence via {matched_summary}.",
            )

    if best_detail is not None:
        return best_detail

    return KeywordMatchDetail(
        keyword=keyword,
        status="missing",
        match_type="none",
        credit=0.0,
        evidence="",
        explanation=f"No exact, variation, synonym, or fuzzy match found for '{keyword}'.",
    )


def extract_candidate_keywords(
    reference_answer: Optional[str],
    max_keywords: int = 10,
) -> List[str]:
    """Extract candidate keywords from a reference answer when none are supplied."""
    prep = preprocess_text(reference_answer)
    if prep.is_empty:
        return []

    counts = Counter(
        tok for tok in prep.content_tokens if len(tok) >= 3 and not tok.isdigit()
    )
    # Preserve appearance order as tie-breaker
    order_index: Dict[str, int] = {}
    for idx, tok in enumerate(prep.content_tokens):
        order_index.setdefault(tok, idx)

    ranked = sorted(
        counts.keys(),
        key=lambda t: (-counts[t], order_index.get(t, 0)),
    )
    return ranked[:max_keywords]


def analyze_keywords(
    student_answer: Optional[str],
    keywords: Sequence[str],
    custom_synonyms: Optional[Dict[str, Sequence[str]]] = None,
    config: Optional[KeywordConfig] = None,
    reference_answer: Optional[str] = None,
) -> KeywordAnalysisResult:
    """Analyze target keyword presence, variations, synonyms, and coverage.

    Args:
        student_answer: Student's text answer (None/empty handled safely).
        keywords: Target keywords or key phrases defined by the teacher.
        custom_synonyms: Optional extra synonym mappings ``{term: [syn1, ...]}``.
        config: Optional ``KeywordConfig`` overriding default matching settings.
        reference_answer: Optional reference answer used to avoid flagging brief
            list-style factual answers as keyword-only.

    Returns:
        ``KeywordAnalysisResult`` with matched/missing lists, coverage ratio,
        duplicate tracking, and per-keyword evidence.
    """
    cfg = config or KeywordConfig()
    unique_keywords, duplicates = _deduplicate_keywords(keywords)
    preprocessed = preprocess_text(student_answer)
    ref_word_count = preprocess_text(reference_answer).word_count if reference_answer else None
    synonym_map = _build_synonym_map(custom_synonyms)

    if not unique_keywords:
        return KeywordAnalysisResult(
            duplicate_keywords_ignored=duplicates,
            coverage=0.0,
            weighted_coverage=0.0,
            total_unique_keywords=0,
            is_keyword_only_style=_detect_keyword_only_style(preprocessed, ref_word_count),
        )

    if preprocessed.is_empty:
        details = [
            KeywordMatchDetail(
                keyword=kw,
                status="missing",
                match_type="none",
                credit=0.0,
                evidence="",
                explanation="Student answer is empty.",
            )
            for kw in unique_keywords
        ]
        return KeywordAnalysisResult(
            matched_keywords=[],
            missing_keywords=list(unique_keywords),
            duplicate_keywords_ignored=duplicates,
            coverage=0.0,
            weighted_coverage=0.0,
            total_unique_keywords=len(unique_keywords),
            is_keyword_only_style=False,
            details=details,
        )

    # Pre-tokenize all keywords to identify shared modifier words (e.g., "data")
    kw_token_lists: List[List[str]] = []
    token_doc_freq: Counter[str] = Counter()
    for kw in unique_keywords:
        ktoks = preprocess_text(kw).content_tokens
        if not ktoks:
            ktoks = tokenize_text(kw, lowercase=True)
        kw_token_lists.append(ktoks)
        for tok in set(ktoks):
            token_doc_freq[tok] += 1

    # Words appearing in >=2 keywords (when there are >=2 keywords) are shared modifiers
    shared_modifiers: Set[str] = {
        tok
        for tok, freq in token_doc_freq.items()
        if len(unique_keywords) >= 2 and freq >= 2
    }

    sentence_preps = [preprocess_text(s) for s in preprocessed.sentences]
    if not sentence_preps:
        sentence_preps = [preprocessed]

    details: List[KeywordMatchDetail] = []
    matched: List[str] = []
    missing: List[str] = []
    total_credit = 0.0

    for kw, ktoks in zip(unique_keywords, kw_token_lists):
        detail = _match_single_keyword(
            keyword=kw,
            kw_tokens=ktoks,
            shared_modifiers=shared_modifiers,
            preprocessed=preprocessed,
            sentence_preps=sentence_preps,
            synonym_map=synonym_map,
            config=cfg,
        )
        details.append(detail)
        if detail.status == "present":
            matched.append(kw)
            total_credit += detail.credit
        else:
            missing.append(kw)

    n = len(unique_keywords)
    coverage = len(matched) / n
    weighted_coverage = total_credit / n

    return KeywordAnalysisResult(
        matched_keywords=matched,
        missing_keywords=missing,
        duplicate_keywords_ignored=duplicates,
        coverage=round(coverage, 4),
        weighted_coverage=round(weighted_coverage, 4),
        total_unique_keywords=n,
        is_keyword_only_style=_detect_keyword_only_style(preprocessed, ref_word_count),
        details=details,
    )
