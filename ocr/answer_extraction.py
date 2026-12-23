"""Context-aware question detection and answer separation module.

Separates extracted answer-sheet text into individual structured question and
answer entries while avoiding false splits on numbered lists embedded inside
answers. Supports multi-page documents, missing question numbers, empty
answers, and duplicate question numbers with explicit manual-review flags.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

# Explicit question-prefix patterns (high confidence)
_EXPLICIT_Q_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("Q_PREFIX", re.compile(r"^\s*(?:Q(?:ues(?:tion)?)?\.?\s*[-:]?\s*(\d{1,3}[a-zA-Z]?))\s*[:.)\-]\s*(.*)$", re.IGNORECASE)),
    ("Q_SPACE", re.compile(r"^\s*Question\s+(\d{1,3}[a-zA-Z]?)\s+(.*)$", re.IGNORECASE)),
    ("Q_ONLY", re.compile(r"^\s*Q(\d{1,3}[a-zA-Z]?)\s*$", re.IGNORECASE)),
)

# Standalone answer-number labels (e.g., "Ans 1: ..." when student didn't copy question text)
_ANS_NUM_PATTERN = re.compile(
    r"^\s*(?:Ans(?:wer)?\.?\s*[-:]?\s*(\d{1,3}[a-zA-Z]?))\s*[:.)\-]\s*(.*)$",
    re.IGNORECASE,
)

# Ambiguous numeric-only line patterns ("1. ...", "2) ...") — require context checks!
_NUMERIC_DOT_PATTERN = re.compile(r"^\s*(\d{1,3})\s*\.\s+(.*)$")
_NUMERIC_PAREN_PATTERN = re.compile(r"^\s*(\d{1,3})\s*\)\s+(.*)$")

# Answer-start heading within a question block ("Answer: ...", "Ans: ...", "Sol:")
_ANSWER_HEADING_PATTERN = re.compile(r"^\s*(?:Answer|Ans|Solution|Sol)\.?\s*[:\-]\s*(.*)$", re.IGNORECASE)

# Lines ending with these phrases strongly indicate the following "1. / 2." lines are list items
_LIST_INTRO_CUE_PATTERN = re.compile(
    r"(?:\b(?:following|such as|include|includes|including|are|namely|types|features|steps|pillars|operations|stages|phases|components|advantages|disadvantages|examples|reasons|points|kinds|categories)\s*:?\s*$|:\s*$)",
    re.IGNORECASE,
)

# Question-like prompt starters that reinforce a numeric line is a question rather than a list item
_QUESTION_STARTER_PATTERN = re.compile(
    r"^(?:explain|define|describe|what|why|how|when|where|which|who|compare|differentiate|distinguish|list|state|discuss|write|outline|illustrate|mention|give|calculate|derive|prove|solve|find|draw|enumerate|briefly|short\s+note|justify|analyze|evaluate)\b",
    re.IGNORECASE,
)


@dataclass
class PageTextInput:
    """Page-level text unit passed into answer extraction."""

    page_number: int
    text: str


@dataclass
class ExtractedQuestion:
    """Structured representation of a single question and its answer."""

    question_number: str
    question_text: str
    answer_text: str
    page_numbers: List[int] = field(default_factory=list)
    is_empty_answer: bool = False
    is_duplicate: bool = False
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "question_number": self.question_number,
            "question_text": self.question_text,
            "answer_text": self.answer_text,
            "page_numbers": self.page_numbers,
            "is_empty_answer": self.is_empty_answer,
            "is_duplicate": self.is_duplicate,
            "warnings": self.warnings,
        }


@dataclass
class AnswerExtractionResult:
    """Structured JSON-serializable output of question-answer separation."""

    total_questions: int
    questions: List[ExtractedQuestion] = field(default_factory=list)
    unassigned_text: str = ""
    raw_extracted_text: str = ""
    ambiguous_structure: bool = False
    requires_manual_review: bool = False
    review_reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "total_questions": self.total_questions,
            "questions": [q.to_dict() for q in self.questions],
            "unassigned_text": self.unassigned_text,
            "ambiguous_structure": self.ambiguous_structure,
            "requires_manual_review": self.requires_manual_review,
            "review_reasons": self.review_reasons,
            "raw_extracted_text": self.raw_extracted_text,
        }


def _normalize_q_label(raw_num: str) -> str:
    """Standardize question labels like '01' or '1' -> 'Q1', '1a' -> 'Q1a'."""
    match = re.match(r"^0*(\d+)([a-zA-Z]?)$", raw_num.strip())
    if match:
        digits = match.group(1) or "0"
        suffix = match.group(2).lower()
        return f"Q{digits}{suffix}"
    return f"Q{raw_num.strip()}"


def _extract_numeric_int(q_label: str) -> Optional[int]:
    match = re.match(r"^Q(\d+)", q_label)
    return int(match.group(1)) if match else None


def _join_answer_lines(lines: List[str]) -> str:
    """Join answer lines preserving paragraph breaks and embedded list items."""
    if not lines:
        return ""
    blocks: List[str] = []
    current_para: List[str] = []

    for ln in lines:
        stripped = ln.strip()
        if not stripped:
            if current_para:
                blocks.append(" ".join(current_para))
                current_para = []
            continue

        # Keep numbered/bulleted list lines clearly separated on new lines
        is_list_item = bool(re.match(r"^(?:\d+[.)]|[-*•])\s+", stripped))
        if is_list_item:
            if current_para:
                blocks.append(" ".join(current_para))
                current_para = []
            blocks.append(stripped)
        else:
            current_para.append(stripped)

    if current_para:
        blocks.append(" ".join(current_para))

    return "\n".join(blocks).strip()


def _detect_line_marker(
    line: str,
    dominant_style: Optional[str],
    has_active_question: bool,
    prev_non_empty: str,
    last_q_num: Optional[int],
    in_answer_section: bool,
    in_list_context: bool,
) -> Optional[Tuple[str, str, str, bool]]:
    """Detect whether a line starts a new question.

    Returns ``(style, q_label, remainder_text, is_answer_only_marker)`` or ``None``.
    """
    # 1. Explicit high-confidence Q markers (always win unless empty gibberish)
    for style, pat in _EXPLICIT_Q_PATTERNS:
        m = pat.match(line)
        if m:
            q_num = m.group(1)
            rem = m.group(2).strip() if m.lastindex and m.lastindex >= 2 else ""
            return (style, _normalize_q_label(q_num), rem, False)

    # 2. Standalone "Ans 1:" / "Answer 2:" markers
    am = _ANS_NUM_PATTERN.match(line)
    if am:
        q_num = am.group(1)
        rem = am.group(2).strip()
        return ("ANS_PREFIX", _normalize_q_label(q_num), rem, True)

    # 3. Numeric markers ("1. ...", "2) ...") — strictly context-aware!
    for style, pat in (("NUM_DOT", _NUMERIC_DOT_PATTERN), ("NUM_PAREN", _NUMERIC_PAREN_PATTERN)):
        m = pat.match(line)
        if not m:
            continue
        num_int = int(m.group(1))
        rem = m.group(2).strip()
        if not rem:
            return None

        # If the document already uses explicit Q-prefix style, numeric lines are list items!
        if dominant_style in ("Q_PREFIX", "Q_SPACE", "Q_ONLY", "ANS_PREFIX"):
            return None

        # If we're currently inside a list introduced by "following:", "such as:", etc.,
        # treat consecutive numbers as list items unless line clearly starts a new question prompt.
        looks_like_q_prompt = bool(_QUESTION_STARTER_PATTERN.match(rem)) or rem.endswith("?")
        if in_list_context and not looks_like_q_prompt:
            return None

        # Right after a list-introducing line ("Features include:", "The steps are:")
        if prev_non_empty and _LIST_INTRO_CUE_PATTERN.search(prev_non_empty) and not looks_like_q_prompt:
            return None

        # If already inside an answer body AND dominant style is NOT clearly numeric questions,
        # require question-like wording or matching next sequence number without being in a list.
        if has_active_question and in_answer_section:
            if num_int == 1 and last_q_num is not None and last_q_num >= 1 and not looks_like_q_prompt:
                # Sudden restart to "1." inside an answer body -> embedded list!
                return None
            if not looks_like_q_prompt and (
                dominant_style is None
                or (last_q_num is not None and num_int != last_q_num + 1)
            ):
                return None

        # If no question seen yet, accept "1."/"1)" only if line looks like a question
        # OR starts a clean sequence from 1.
        if not has_active_question:
            if looks_like_q_prompt or num_int == 1:
                return (style, _normalize_q_label(str(num_int)), rem, False)
            return None

        return (style, _normalize_q_label(str(num_int)), rem, False)

    return None


def _infer_dominant_style(all_lines: Sequence[Tuple[int, str]]) -> Optional[str]:
    """Scan the full document first to detect whether Q-prefix or numeric headings dominate."""
    explicit_hits = 0
    ans_hits = 0
    num_dot_q_hits = 0
    num_paren_q_hits = 0

    for _, line in all_lines:
        stripped = line.strip()
        if not stripped:
            continue
        if any(pat.match(stripped) for _, pat in _EXPLICIT_Q_PATTERNS):
            explicit_hits += 1
        elif _ANS_NUM_PATTERN.match(stripped):
            ans_hits += 1
        else:
            md = _NUMERIC_DOT_PATTERN.match(stripped)
            if md and (_QUESTION_STARTER_PATTERN.match(md.group(2).strip()) or md.group(2).strip().endswith("?")):
                num_dot_q_hits += 1
            mp = _NUMERIC_PAREN_PATTERN.match(stripped)
            if mp and (_QUESTION_STARTER_PATTERN.match(mp.group(2).strip()) or mp.group(2).strip().endswith("?")):
                num_paren_q_hits += 1

    if explicit_hits >= 1:
        return "Q_PREFIX"
    if ans_hits >= 1:
        return "ANS_PREFIX"
    if num_dot_q_hits >= 1 and num_dot_q_hits >= num_paren_q_hits:
        return "NUM_DOT"
    if num_paren_q_hits >= 1:
        return "NUM_PAREN"
    return None


def separate_questions_and_answers(
    pages: Sequence[PageTextInput] | str,
    raw_extracted_text: Optional[str] = None,
) -> AnswerExtractionResult:
    """Separate multi-page or single-string OCR text into structured Q&A entries.

    Args:
        pages: Either a list of ``PageTextInput(page_number, text)`` objects or
            a single text string (treated as page 1).
        raw_extracted_text: Optional unmodified raw text to preserve alongside output.

    Returns:
        ``AnswerExtractionResult`` containing structured questions, unassigned
        text, ambiguity/manual-review flags, and preserved raw text.
    """
    if isinstance(pages, str):
        page_inputs = [PageTextInput(page_number=1, text=pages)]
        raw_text = raw_extracted_text if raw_extracted_text is not None else pages
    else:
        page_inputs = list(pages)
        raw_text = (
            raw_extracted_text
            if raw_extracted_text is not None
            else "\n\n".join(p.text for p in page_inputs if p.text.strip())
        )

    all_lines: List[Tuple[int, str]] = []
    for p in page_inputs:
        for ln in (p.text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            all_lines.append((p.page_number, ln))

    if not any(ln.strip() for _, ln in all_lines):
        return AnswerExtractionResult(
            total_questions=0,
            questions=[],
            unassigned_text="",
            raw_extracted_text=raw_text,
            ambiguous_structure=False,
            requires_manual_review=True,
            review_reasons=["No readable text was extracted from the document."],
        )

    dominant_style = _infer_dominant_style(all_lines)
    review_reasons: List[str] = []
    ambiguous = False

    # Collect raw question buckets
    unassigned_lines: List[str] = []
    buckets: List[Dict[str, object]] = []
    current: Optional[Dict[str, object]] = None
    in_answer_section = False
    in_list_context = False
    prev_non_empty = ""
    last_q_num: Optional[int] = None

    for page_num, raw_line in all_lines:
        stripped = raw_line.strip()
        if not stripped:
            if current is not None and in_answer_section:
                current["answer_lines"].append("")  # type: ignore[union-attr]
            elif current is None:
                unassigned_lines.append("")
            in_list_context = False
            continue

        marker = _detect_line_marker(
            line=stripped,
            dominant_style=dominant_style,
            has_active_question=(current is not None),
            prev_non_empty=prev_non_empty,
            last_q_num=last_q_num,
            in_answer_section=in_answer_section,
            in_list_context=in_list_context,
        )

        if marker is not None:
            _, q_label, rem, is_ans_only = marker
            # Check if remainder immediately contains inline "Answer:"
            ans_inline_match = re.search(r"\b(?:Answer|Ans)\s*[:\-]\s*(.*)$", rem, re.IGNORECASE)
            q_lines: List[str] = []
            a_lines: List[str] = []

            if is_ans_only:
                if rem:
                    a_lines.append(rem)
                in_answer_section = True
            elif ans_inline_match:
                q_part = rem[: ans_inline_match.start()].strip()
                a_part = ans_inline_match.group(1).strip()
                if q_part:
                    q_lines.append(q_part)
                if a_part:
                    a_lines.append(a_part)
                in_answer_section = True
            else:
                if rem:
                    q_lines.append(rem)
                in_answer_section = False

            current = {
                "question_number": q_label,
                "question_lines": q_lines,
                "answer_lines": a_lines,
                "pages": [page_num],
                "is_ans_only": is_ans_only,
            }
            buckets.append(current)
            last_q_num = _extract_numeric_int(q_label)
            in_list_context = bool(_LIST_INTRO_CUE_PATTERN.search(stripped))
            prev_non_empty = stripped
            continue

        # Inside an existing question block
        if current is not None:
            pages_list: List[int] = current["pages"]  # type: ignore[assignment]
            if page_num not in pages_list:
                pages_list.append(page_num)

            ans_head = _ANSWER_HEADING_PATTERN.match(stripped)
            if ans_head:
                in_answer_section = True
                rest = ans_head.group(1).strip()
                if rest:
                    current["answer_lines"].append(rest)  # type: ignore[union-attr]
                in_list_context = bool(_LIST_INTRO_CUE_PATTERN.search(stripped))
                prev_non_empty = stripped
                continue

            if not in_answer_section:
                # Transition automatically to answer section after first question line
                # if no explicit "Answer:" heading is used and line doesn't continue a question.
                q_lines_cur: List[str] = current["question_lines"]  # type: ignore[assignment]
                if not q_lines_cur:
                    q_lines_cur.append(stripped)
                elif q_lines_cur[-1].endswith("?") or len(q_lines_cur) >= 1 and (
                    stripped.startswith(("A ", "An ", "The ", "It ", "DBMS", "In ", "Yes", "No", "For ", "1.", "1)", "-", "*"))
                    or q_lines_cur[-1].endswith(".")
                ):
                    in_answer_section = True
                    current["answer_lines"].append(stripped)  # type: ignore[union-attr]
                else:
                    q_lines_cur.append(stripped)
            else:
                current["answer_lines"].append(stripped)  # type: ignore[union-attr]

            # Maintain list-context flag across numbered/bulleted lines
            if _LIST_INTRO_CUE_PATTERN.search(stripped) or re.match(r"^(?:\d+[.)]|[-*•])\s+", stripped):
                in_list_context = True
            else:
                in_list_context = False
        else:
            unassigned_lines.append(stripped)

        prev_non_empty = stripped

    unassigned_text = _join_answer_lines(unassigned_lines)

    # Finalize structured questions with duplicate and empty-answer checks
    seen_labels: Set[str] = set()
    duplicate_labels: List[str] = []
    questions: List[ExtractedQuestion] = []

    for b in buckets:
        q_label = str(b["question_number"])
        q_text = " ".join(b["question_lines"]).strip()  # type: ignore[arg-type]
        a_text = _join_answer_lines(b["answer_lines"])  # type: ignore[arg-type]
        pages_sorted = sorted(set(b["pages"]))  # type: ignore[arg-type]
        warnings: List[str] = []

        is_dup = q_label in seen_labels
        if is_dup:
            duplicate_labels.append(q_label)
            warnings.append(f"Duplicate question number '{q_label}' detected; both entries preserved.")
            ambiguous = True
        else:
            seen_labels.add(q_label)

        is_empty = len(a_text.strip()) == 0
        if is_empty:
            warnings.append(f"Answer for '{q_label}' is empty.")

        if not q_text and not b.get("is_ans_only"):
            warnings.append(f"Question prompt text for '{q_label}' is missing.")

        questions.append(
            ExtractedQuestion(
                question_number=q_label,
                question_text=q_text,
                answer_text=a_text,
                page_numbers=pages_sorted,
                is_empty_answer=is_empty,
                is_duplicate=is_dup,
                warnings=warnings,
            )
        )

    if not questions:
        ambiguous = True
        review_reasons.append(
            "No recognizable question numbers were detected; text preserved in unassigned_text."
        )
    else:
        if unassigned_text:
            ambiguous = True
            review_reasons.append(
                "Some text appeared before the first question number (saved under unassigned_text)."
            )
        if duplicate_labels:
            review_reasons.append(
                f"Duplicate question number(s) found: {', '.join(sorted(set(duplicate_labels)))}."
            )
        empty_qs = [q.question_number for q in questions if q.is_empty_answer]
        if empty_qs:
            review_reasons.append(
                f"Empty answer(s) detected for: {', '.join(empty_qs)}."
            )

    return AnswerExtractionResult(
        total_questions=len(questions),
        questions=questions,
        unassigned_text=unassigned_text,
        raw_extracted_text=raw_text,
        ambiguous_structure=ambiguous,
        requires_manual_review=bool(review_reasons),
        review_reasons=review_reasons,
    )
