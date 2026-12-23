"""Concept-level answer evaluation module.

Evaluates each teacher-defined concept individually rather than comparing only
whole answers. Combines:
- Sentence-level semantic similarity via the cached Sentence-Transformer engine
- Guarded lexical/synonym overlap (prevents single-word false positives)
- Lightweight negation/antonym contradiction detection
- Configurable thresholds from ``ConceptConfig``
- Explainable evidence quoting from the student's answer
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple, Union

import numpy as np

from evaluation.config import (
    ANTONYM_PAIRS,
    ConceptConfig,
    NEGATION_TOKENS,
    SYNONYM_LOOKUP,
)
from evaluation.preprocessing import (
    PreprocessedText,
    preprocess_text,
    stem_token,
)
from evaluation.semantic_similarity import (
    SemanticSimilarityEngine,
    get_default_engine,
)


@dataclass(frozen=True)
class ConceptDefinition:
    """Teacher-defined concept with optional description and aliases."""

    name: str
    description: str = ""
    aliases: Tuple[str, ...] = ()
    weight: float = 1.0

    def query_texts(self) -> List[str]:
        """Return deduplicated textual representations used for matching."""
        candidates = [self.name]
        if self.description.strip():
            candidates.append(f"{self.name}: {self.description.strip()}")
            candidates.append(self.description.strip())
        candidates.extend(a.strip() for a in self.aliases if a.strip())

        seen: Set[str] = set()
        unique: List[str] = []
        for text in candidates:
            clean = re.sub(r"\s+", " ", text).strip()
            key = clean.lower()
            if clean and key not in seen:
                seen.add(key)
                unique.append(clean)
        return unique


ConceptInput = Union[str, Dict[str, object], ConceptDefinition]


@dataclass(frozen=True)
class ConceptMatchDetail:
    """Detailed evaluation outcome for a single concept."""

    concept: str
    status: str  # "present", "partial", or "missing"
    combined_score: float
    semantic_score: float
    lexical_score: float
    evidence: str
    matched_query: str
    explanation: str
    contradiction_detected: bool = False
    contradiction_reason: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {
            "concept": self.concept,
            "status": self.status,
            "combined_score": round(self.combined_score, 4),
            "semantic_score": round(self.semantic_score, 4),
            "lexical_score": round(self.lexical_score, 4),
            "evidence": self.evidence,
            "matched_query": self.matched_query,
            "explanation": self.explanation,
            "contradiction_detected": self.contradiction_detected,
            "contradiction_reason": self.contradiction_reason,
        }


@dataclass
class ConceptAnalysisResult:
    """Aggregate concept-level evaluation output."""

    covered_concepts: List[str] = field(default_factory=list)
    partially_covered_concepts: List[str] = field(default_factory=list)
    missing_concepts: List[str] = field(default_factory=list)
    duplicate_concepts_ignored: List[str] = field(default_factory=list)
    coverage: float = 0.0
    strict_coverage: float = 0.0
    total_unique_concepts: int = 0
    contradiction_detected: bool = False
    contradiction_reasons: List[str] = field(default_factory=list)
    details: List[ConceptMatchDetail] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "covered_concepts": self.covered_concepts,
            "partially_covered_concepts": self.partially_covered_concepts,
            "missing_concepts": self.missing_concepts,
            "duplicate_concepts_ignored": self.duplicate_concepts_ignored,
            "coverage": round(self.coverage, 4),
            "strict_coverage": round(self.strict_coverage, 4),
            "total_unique_concepts": self.total_unique_concepts,
            "contradiction_detected": self.contradiction_detected,
            "contradiction_reasons": self.contradiction_reasons,
            "details": [d.to_dict() for d in self.details],
        }


def normalize_concepts(
    concepts: Sequence[ConceptInput],
) -> Tuple[List[ConceptDefinition], List[str]]:
    """Convert flexible concept inputs into deduplicated ConceptDefinition objects."""
    seen: Set[str] = set()
    unique: List[ConceptDefinition] = []
    duplicates: List[str] = []

    for item in concepts:
        if isinstance(item, ConceptDefinition):
            cdef = item
        elif isinstance(item, str):
            name = re.sub(r"\s+", " ", item).strip()
            if not name:
                continue
            cdef = ConceptDefinition(name=name)
        elif isinstance(item, dict):
            raw_name = str(item.get("name", "")).strip()
            if not raw_name:
                continue
            raw_desc = str(item.get("description", "") or "").strip()
            raw_aliases = item.get("aliases", [])
            aliases_tuple = (
                tuple(str(a).strip() for a in raw_aliases if str(a).strip())
                if isinstance(raw_aliases, (list, tuple, set))
                else ()
            )
            raw_weight = item.get("weight", 1.0)
            try:
                weight = float(raw_weight)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                raise ValueError(
                    f"Invalid concept weight '{raw_weight}' for concept '{raw_name}'."
                )
            if weight <= 0:
                raise ValueError(
                    f"Concept weight must be positive for concept '{raw_name}', got {weight}."
                )
            cdef = ConceptDefinition(
                name=re.sub(r"\s+", " ", raw_name),
                description=raw_desc,
                aliases=aliases_tuple,
                weight=weight,
            )
        else:
            raise TypeError(
                f"Unsupported concept entry type: {type(item).__name__}. "
                "Expected str, dict, or ConceptDefinition."
            )

        key = cdef.name.lower()
        if key in seen:
            duplicates.append(cdef.name)
        else:
            seen.add(key)
            unique.append(cdef)

    return unique, duplicates


def _concept_lexical_score(
    query_prep: PreprocessedText,
    sentence_prep: PreprocessedText,
    shared_tokens: Set[str],
    config: ConceptConfig,
    use_synonyms: bool = True,
) -> Tuple[float, List[str], int]:
    """Compute guarded lexical/synonym overlap between concept query and sentence.

    Prevents single generic/shared word overlaps from inflating concept scores.
    When ``use_synonyms`` is False (used for short aliases), matches exact and
    stemmed forms only to prevent cross-domain synonym collisions such as
    ``access control`` matching ``retrieve`` + ``manage``.
    Returns ``(lexical_score, matched_terms, matched_distinct_count)``.
    """
    q_tokens = query_prep.content_tokens
    if not q_tokens or sentence_prep.is_empty:
        return 0.0, [], 0

    s_tokens = set(sentence_prep.tokens)
    s_stems = {stem_token(t) for t in sentence_prep.tokens}

    matched_terms: List[str] = []
    matched_distinct = 0
    total_weight = 0.0
    matched_weight = 0.0

    unique_q = list(dict.fromkeys(q_tokens))
    for tok in unique_q:
        # Shared modifier tokens (e.g. "data" appearing in every concept) get lower weight
        tok_weight = 0.4 if tok in shared_tokens else 1.0
        total_weight += tok_weight
        qstem = stem_token(tok)

        is_hit = False
        if tok in s_tokens:
            is_hit = True
        elif len(qstem) >= 3 and qstem in s_stems:
            is_hit = True
        elif use_synonyms:
            syns = SYNONYM_LOOKUP.get(tok, frozenset())
            if not syns and qstem in SYNONYM_LOOKUP:
                syns = SYNONYM_LOOKUP[qstem]
            for syn in syns:
                if " " in syn:
                    if syn in sentence_prep.normalized_lower:
                        is_hit = True
                        break
                elif syn in s_tokens or (len(stem_token(syn)) >= 3 and stem_token(syn) in s_stems):
                    is_hit = True
                    break

        if is_hit:
            matched_terms.append(tok)
            matched_weight += tok_weight
            if tok not in shared_tokens:
                matched_distinct += 1

    if total_weight == 0.0:
        return 0.0, [], 0

    raw_ratio = matched_weight / total_weight

    # Guardrail: if only a single token overlapped (and query has multiple words)
    # or no distinguishing token matched, cap lexical score tightly.
    if len(unique_q) >= 2 and (len(matched_terms) <= 1 or matched_distinct == 0):
        raw_ratio = min(raw_ratio, config.max_single_word_lexical_score)

    return round(min(1.0, raw_ratio), 4), matched_terms, matched_distinct


def _detect_pair_contradiction(
    reference_prep: PreprocessedText,
    student_prep: PreprocessedText,
) -> Tuple[bool, str]:
    """Detect explicit negation or antonym contradiction between two texts.

    Checks sentence-level alignment to keep false positives low:
    1. Same content predicate appears with flipped negation polarity.
    2. Explicit antonym pair appears across reference and student sentences
       that share topical overlap.
    """
    if reference_prep.is_empty or student_prep.is_empty:
        return False, ""

    ref_sentences = [preprocess_text(s) for s in reference_prep.sentences] or [reference_prep]
    stu_sentences = [preprocess_text(s) for s in student_prep.sentences] or [student_prep]

    # Build symmetric antonym lookup
    antonym_map: Dict[str, Set[str]] = {}
    for a, b in ANTONYM_PAIRS:
        antonym_map.setdefault(a, set()).add(b)
        antonym_map.setdefault(b, set()).add(a)

    # Core claim-negation tokens (exclude qualifying prepositions like "without"
    # so phrases such as "views the top element without removing it" do not flip polarity).
    claim_negations = NEGATION_TOKENS - {"without", "unlike", "except", "lack", "lacks", "lacking"}
    # Words expressing removal/absence of an undesirable property
    # (so "no repeating groups" agrees with "without multi-valued cells" or "removes partial dependencies").
    prevent_or_remove_words = {
        "avoid", "avoids", "reduce", "reduces", "eliminate", "eliminates",
        "remove", "removes", "forbid", "forbids", "disable", "disables",
        "free", "without", "no", "not", "never", "neither", "nor", "none",
        "lack", "lacks", "drop", "drops", "clear", "clears", "minimize",
        "minimizes", "skip", "skips", "single", "indivisible", "atomic",
    }
    conditional_words = {"unless", "otherwise", "without", "if"}
    all_ref_tokens = set(reference_prep.tokens)
    all_stu_tokens = set(student_prep.tokens)

    # Identify contrastive antonym pairs where BOTH terms appear in the reference
    # (e.g., comparison questions like "TCP is slower while UDP is faster" or
    # "public key vs private key"). Never flag those as contradictions.
    contrastive_skip: Set[Tuple[str, str]] = set()
    for a, b in ANTONYM_PAIRS:
        if (a in all_ref_tokens and b in all_ref_tokens) or (
            a in all_stu_tokens and b in all_stu_tokens
        ):
            contrastive_skip.add((a, b))
            contrastive_skip.add((b, a))

    for rs in ref_sentences:
        r_content = set(rs.content_tokens) - NEGATION_TOKENS
        r_stems = {stem_token(t) for t in r_content}
        if not r_content:
            continue
        r_claim_negs = [t for t in rs.tokens if t in claim_negations]
        r_has_neg = len(r_claim_negs) > 0
        r_tokens = set(rs.tokens)
        r_is_prevent = bool(r_tokens & prevent_or_remove_words)

        for ss in stu_sentences:
            s_content = set(ss.content_tokens) - NEGATION_TOKENS
            s_stems = {stem_token(t) for t in s_content}
            if not s_content:
                continue
            s_claim_negs = [t for t in ss.tokens if t in claim_negations]
            s_has_neg = len(s_claim_negs) > 0
            s_tokens = set(ss.tokens)
            s_is_prevent = bool(s_tokens & prevent_or_remove_words)
            s_is_conditional = bool(s_tokens & conditional_words)

            overlap_stems = r_stems & s_stems
            # Need meaningful shared topic (>= 2 shared content stems, or >=1 for short refs)
            min_overlap = 1 if len(r_stems) <= 2 else 2
            if len(overlap_stems) < min_overlap:
                continue

            # 1. Negation polarity flip on closely matching claim
            overlap_ratio = len(overlap_stems) / max(1, min(len(r_stems), len(s_stems)))
            if r_has_neg != s_has_neg and overlap_ratio >= 0.55:
                # Skip when both sentences express prevention/absence/removal (e.g. "no repeating groups" vs "without multi-valued cells")
                if r_is_prevent and s_is_prevent:
                    pass
                elif s_has_neg and not r_has_neg and not r_is_prevent and not s_is_conditional:
                    # Verify a claim-negation token is close to a shared topic word (within 4 tokens)
                    neg_indices = [i for i, t in enumerate(ss.tokens) if t in claim_negations]
                    shared_indices = [
                        i for i, t in enumerate(ss.tokens) if stem_token(t) in overlap_stems
                    ]
                    if any(
                        abs(ni - si) <= 4
                        for ni in neg_indices
                        for si in shared_indices
                    ):
                        neg_word = s_claim_negs[0]
                        return (
                            True,
                            f"Negation flip detected ('{neg_word}') against reference statement: '{rs.semantic_text}'",
                        )
                elif r_has_neg and not s_has_neg and not s_is_prevent and overlap_ratio >= 0.65:
                    return (
                        True,
                        f"Student statement omits negation present in reference: '{rs.semantic_text}'",
                    )

            # 2. Explicit antonym swap on same topic (skipping contrastive pairs present in both sides)
            for rtok in r_tokens:
                ants = antonym_map.get(rtok)
                if not ants:
                    continue
                for ant in ants:
                    if (rtok, ant) in contrastive_skip:
                        continue
                    if ant in s_tokens and rtok not in s_tokens:
                        # Guard: if student negated the antonym (e.g., "not low-level" vs "high-level"),
                        # that agrees rather than contradicts.
                        ant_indices = [i for i, t in enumerate(ss.tokens) if t == ant]
                        neg_indices = [i for i, t in enumerate(ss.tokens) if t in NEGATION_TOKENS]
                        ant_negated = any(
                            0 < ai - ni <= 3
                            for ni in neg_indices
                            for ai in ant_indices
                        )
                        if not ant_negated:
                            return (
                                True,
                                f"Antonym contradiction: student states '{ant}' while reference states '{rtok}'.",
                            )

    return False, ""


def detect_answer_contradiction(
    reference_answer: Optional[str],
    student_answer: Optional[str],
) -> Tuple[bool, str]:
    """Check whether a student answer directly contradicts the reference answer."""
    return _detect_pair_contradiction(
        preprocess_text(reference_answer),
        preprocess_text(student_answer),
    )


def evaluate_concepts(
    student_answer: Optional[str],
    concepts: Sequence[ConceptInput],
    reference_answer: Optional[str] = None,
    engine: Optional[SemanticSimilarityEngine] = None,
    config: Optional[ConceptConfig] = None,
) -> ConceptAnalysisResult:
    """Evaluate coverage of teacher-defined concepts in a student answer.

    Args:
        student_answer: Student's text answer.
        concepts: Sequence of concept names, dicts (with ``name``, optional
            ``description`` and ``aliases``), or ``ConceptDefinition`` objects.
        reference_answer: Optional full reference answer used for contradiction
            checking.
        engine: Optional pre-initialized ``SemanticSimilarityEngine``.
        config: Optional ``ConceptConfig`` overriding default thresholds.

    Returns:
        ``ConceptAnalysisResult`` containing covered, partially covered, and
        missing concepts, coverage ratios, contradiction flags, and evidence.
    """
    cfg = config or ConceptConfig()
    unique_concepts, duplicates = normalize_concepts(concepts)
    stu_prep = preprocess_text(student_answer)

    if not unique_concepts:
        return ConceptAnalysisResult(
            duplicate_concepts_ignored=duplicates,
            coverage=0.0,
            strict_coverage=0.0,
            total_unique_concepts=0,
        )

    if stu_prep.is_empty:
        details = [
            ConceptMatchDetail(
                concept=c.name,
                status="missing",
                combined_score=0.0,
                semantic_score=0.0,
                lexical_score=0.0,
                evidence="",
                matched_query=c.name,
                explanation="Student answer is empty.",
            )
            for c in unique_concepts
        ]
        return ConceptAnalysisResult(
            covered_concepts=[],
            partially_covered_concepts=[],
            missing_concepts=[c.name for c in unique_concepts],
            duplicate_concepts_ignored=duplicates,
            coverage=0.0,
            strict_coverage=0.0,
            total_unique_concepts=len(unique_concepts),
            details=details,
        )

    # Global reference-vs-student contradiction check
    ref_contradiction, ref_contradiction_reason = (
        detect_answer_contradiction(reference_answer, student_answer)
        if reference_answer
        else (False, "")
    )

    sentence_preps = [preprocess_text(s) for s in stu_prep.sentences]
    sentence_preps = [sp for sp in sentence_preps if not sp.is_empty]
    if not sentence_preps:
        sentence_preps = [stu_prep]

    # Add adjacent 2-sentence sliding windows so concepts spanning two consecutive
    # sentences (e.g. "peek views top. Operations run in O(1).") can be matched coherently.
    window_preps: List[PreprocessedText] = list(sentence_preps)
    if len(sentence_preps) >= 2:
        for i in range(len(sentence_preps) - 1):
            pair_text = f"{sentence_preps[i].semantic_text} {sentence_preps[i + 1].semantic_text}"
            window_preps.append(preprocess_text(pair_text))

    candidate_texts = [sp.semantic_text for sp in window_preps]
    # Also identify shared modifier words across concept names (e.g. "data")
    name_token_freq: Counter[str] = Counter()
    for c in unique_concepts:
        for tok in set(preprocess_text(c.name).content_tokens):
            name_token_freq[tok] += 1
    shared_tokens: Set[str] = {
        tok
        for tok, freq in name_token_freq.items()
        if len(unique_concepts) >= 2 and freq >= 2
    }

    # Build flat list of all query variants for a single batched embedding call
    all_queries: List[str] = []
    query_spans: List[Tuple[int, int]] = []
    # Track which query indices are aliases (distinct from primary name/description)
    query_is_alias: List[bool] = []
    for c in unique_concepts:
        qlist = c.query_texts()
        desc_queries = {c.name.lower()}
        if c.description.strip():
            desc_queries.add(f"{c.name}: {c.description.strip()}".lower())
            desc_queries.add(c.description.strip().lower())
        start = len(all_queries)
        all_queries.extend(qlist)
        query_is_alias.extend(q.lower() not in desc_queries for q in qlist)
        query_spans.append((start, len(all_queries)))

    active_engine = engine or get_default_engine()
    sim_matrix: np.ndarray = active_engine.compute_similarity_matrix(
        all_queries, candidate_texts
    )

    details: List[ConceptMatchDetail] = []
    covered: List[str] = []
    partial: List[str] = []
    missing: List[str] = []
    contradiction_reasons: List[str] = []
    if ref_contradiction and ref_contradiction_reason:
        contradiction_reasons.append(ref_contradiction_reason)

    total_weight = sum(c.weight for c in unique_concepts)
    weighted_earned = 0.0

    for cdef, (q_start, q_end) in zip(unique_concepts, query_spans):
        best_combined = -1.0
        best_sem = 0.0
        best_lex = 0.0
        best_distinct = 0
        best_exact_alias_hit = False
        best_sent_prep = sentence_preps[0]
        best_query = cdef.name
        best_lex_terms: List[str] = []

        for q_idx in range(q_start, q_end):
            q_text = all_queries[q_idx]
            q_prep = preprocess_text(q_text)
            is_alias = query_is_alias[q_idx]

            for s_idx, sp in enumerate(window_preps):
                sem_score = float(sim_matrix[q_idx, s_idx])
                lex_score, lex_terms, distinct_hits = _concept_lexical_score(
                    q_prep, sp, shared_tokens, cfg, use_synonyms=(not is_alias)
                )
                # Explicit teacher-defined alias present verbatim (e.g. "VoIP", "BFS")
                # should not be suppressed just because a 1-word alias has low cosine to a long window.
                exact_alias_hit = (
                    is_alias
                    and distinct_hits > 0
                    and lex_score >= 0.99
                    and re.search(rf"(?<!\w){re.escape(q_text.lower())}(?!\w)", sp.normalized_lower) is not None
                )
                combined = cfg.semantic_weight * sem_score + cfg.lexical_weight * lex_score
                if exact_alias_hit:
                    combined = max(combined, 0.56)
                elif is_alias and distinct_hits > 0 and sem_score >= cfg.partial_semantic_threshold:
                    combined = min(1.0, combined + cfg.alias_bonus)

                if combined > best_combined:
                    best_combined = combined
                    best_sem = sem_score
                    best_lex = lex_score
                    best_distinct = distinct_hits
                    best_exact_alias_hit = exact_alias_hit
                    best_sent_prep = sp
                    best_query = q_text
                    best_lex_terms = lex_terms

        # Concept-specific contradiction check against matched sentence
        concept_ref_text = cdef.description or cdef.name
        c_contra, c_contra_reason = _detect_pair_contradiction(
            preprocess_text(concept_ref_text), best_sent_prep
        )
        if c_contra and c_contra_reason:
            contradiction_reasons.append(f"[{cdef.name}] {c_contra_reason}")
            best_combined *= cfg.contradiction_penalty

        # Determine status using configurable thresholds with shared-word protection
        if c_contra:
            status = "missing"
            explanation = (
                f"Concept '{cdef.name}' appears contradicted by the student sentence. "
                f"{c_contra_reason}"
            )
        elif best_sem < 0.34 and not best_exact_alias_hit:
            # Semantic floor prevents accidental lexical/synonym collisions on unrelated sentences
            status = "missing"
            explanation = (
                f"Concept '{cdef.name}' was not sufficiently found "
                f"(semantic={best_sem:.2f} below floor 0.34; lexical={best_lex:.2f})."
            )
        elif best_distinct == 0:
            # No distinguishing lexical or synonym term matched: require strong
            # semantic evidence so shared domain nouns (e.g. "data") cannot trigger
            # false positives for missing concepts.
            if best_sem >= cfg.semantic_only_present_threshold:
                status = "present"
                explanation = (
                    f"Concept '{cdef.name}' is covered via strong semantic match "
                    f"(semantic={best_sem:.2f}, no direct keyword overlap)."
                )
            elif best_sem >= cfg.semantic_only_partial_threshold:
                status = "partial"
                explanation = (
                    f"Concept '{cdef.name}' may be partially addressed semantically "
                    f"(semantic={best_sem:.2f}) but lacks explicit terminology."
                )
            else:
                status = "missing"
                explanation = (
                    f"Concept '{cdef.name}' was not sufficiently found "
                    f"(semantic={best_sem:.2f}, lexical={best_lex:.2f}; "
                    f"no distinguishing term matched)."
                )
        elif (
            best_combined >= cfg.combined_present_threshold
            or (best_sem >= cfg.strong_semantic_threshold and best_lex >= 0.30)
        ):
            status = "present"
            lex_note = (
                f"lexical matches={best_lex_terms}" if best_lex_terms else "primarily semantic match"
            )
            explanation = (
                f"Concept '{cdef.name}' is covered (combined={best_combined:.2f}, "
                f"semantic={best_sem:.2f}, lexical={best_lex:.2f}; {lex_note})."
            )
        elif (
            best_combined >= cfg.combined_partial_threshold
            or best_sem >= cfg.partial_semantic_threshold
        ):
            status = "partial"
            explanation = (
                f"Concept '{cdef.name}' is partially addressed "
                f"(combined={best_combined:.2f}, semantic={best_sem:.2f}, "
                f"lexical={best_lex:.2f}) but lacks complete explanation."
            )
        else:
            status = "missing"
            explanation = (
                f"Concept '{cdef.name}' was not sufficiently found "
                f"(best combined={best_combined:.2f}, semantic={best_sem:.2f}, "
                f"lexical={best_lex:.2f} below threshold {cfg.combined_partial_threshold:.2f})."
            )

        evidence = best_sent_prep.semantic_text if status != "missing" else ""
        detail = ConceptMatchDetail(
            concept=cdef.name,
            status=status,
            combined_score=round(max(0.0, best_combined), 4),
            semantic_score=round(best_sem, 4),
            lexical_score=round(best_lex, 4),
            evidence=evidence,
            matched_query=best_query,
            explanation=explanation,
            contradiction_detected=c_contra,
            contradiction_reason=c_contra_reason,
        )
        details.append(detail)

        if status == "present":
            covered.append(cdef.name)
            weighted_earned += cdef.weight
        elif status == "partial":
            partial.append(cdef.name)
            weighted_earned += 0.5 * cdef.weight
        else:
            missing.append(cdef.name)

    coverage = weighted_earned / total_weight if total_weight > 0 else 0.0
    strict_coverage = len(covered) / len(unique_concepts)

    return ConceptAnalysisResult(
        covered_concepts=covered,
        partially_covered_concepts=partial,
        missing_concepts=missing,
        duplicate_concepts_ignored=duplicates,
        coverage=round(coverage, 4),
        strict_coverage=round(strict_coverage, 4),
        total_unique_concepts=len(unique_concepts),
        contradiction_detected=ref_contradiction or any(d.contradiction_detected for d in details),
        contradiction_reasons=list(dict.fromkeys(contradiction_reasons)),
        details=details,
    )
