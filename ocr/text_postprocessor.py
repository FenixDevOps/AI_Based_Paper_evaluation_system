"""Non-destructive OCR text postprocessing module.

Cleans whitespace, line breaks, and obvious scanning artefacts while strictly
preserving technical terms, mathematical expressions, question numbers, and
paragraph boundaries. Always retains ``raw_text`` for comparison.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List

# Hyphenated line-wrap pattern: "manage-\nment" -> "management"
_HYPHEN_WRAP_PATTERN = re.compile(r"([A-Za-z]{2,})-\s*\n\s*([a-z]{2,})")

# Control characters except tab and newline
_CONTROL_CHARS_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Standalone scanning noise lines (e.g. "___", "| |", "~ ~", "...")
_ARTEFACT_LINE_PATTERN = re.compile(r"^[\s\|_~`·•■□▪▫°¨^*.,;:'\"\-=]{1,20}$")

# Safe OCR punctuation fixes (e.g., "Q1 :" -> "Q1:", "word , next" -> "word, next")
_SPACE_BEFORE_PUNCT_PATTERN = re.compile(r"\s+([,.;:?!])")
_MULTI_SPACE_PATTERN = re.compile(r"[ \t\u00a0]+")
_MULTI_BLANK_LINES_PATTERN = re.compile(r"\n{3,}")

# Unicode smart-quote/dash normalization (preserves math symbols >=, <=, !=)
_UNICODE_SAFE_MAP: Dict[str, str] = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2212": "-",
    "\u00a0": " ",
    "\u200b": "",
    "\ufeff": "",
}


@dataclass
class PostprocessedText:
    """Result container keeping both original OCR text and gently cleaned text."""

    raw_text: str
    cleaned_text: str
    lines: List[str] = field(default_factory=list)
    paragraphs: List[str] = field(default_factory=list)
    corrections_applied: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "raw_text": self.raw_text,
            "cleaned_text": self.cleaned_text,
            "paragraphs": self.paragraphs,
            "line_count": len(self.lines),
            "corrections_applied": self.corrections_applied,
        }


def _normalize_unicode_safe(text: str) -> str:
    out = text
    for src, dst in _UNICODE_SAFE_MAP.items():
        if src in out:
            out = out.replace(src, dst)
    return out


def _is_artefact_line(line: str) -> bool:
    """Detect lines made purely of scanning artefacts (never drops Q-numbers or math)."""
    stripped = line.strip()
    if not stripped:
        return False
    if any(ch.isalnum() for ch in stripped):
        return False
    # Preserve standalone short equation-separator lines only if meaningful
    return bool(_ARTEFACT_LINE_PATTERN.match(stripped))


def _normalize_line_safe(line: str) -> str:
    """Clean one line while preserving technical tokens, math, and Q-numbers."""
    cleaned = _MULTI_SPACE_PATTERN.sub(" ", line).strip()
    if not cleaned:
        return ""

    # Remove leading/trailing stray vertical pipe borders from table/margin scans
    cleaned = re.sub(r"^\|\s+", "", cleaned)
    cleaned = re.sub(r"\s+\|$", "", cleaned)

    # Fix spaces before punctuation ("Q1 :" -> "Q1:")
    cleaned = _SPACE_BEFORE_PUNCT_PATTERN.sub(r"\1", cleaned)

    # Safe OCR formatting fix for "Q 1:" -> "Q1:"
    cleaned = re.sub(r"\bQ\s+(\d+)\s*([:.)])", r"Q\1\2", cleaned)
    # Fix classic OCR confusion at start of a question heading: "01: Explain" / "O2: Define" -> "Q1: Explain"
    # Strictly scoped to line-start 0/O + digit(s) + punctuation + space + alphabetic word (never touches decimals/times).
    cleaned = re.sub(r"^([0O])(\d{1,2})\s*([:.)])\s+(?=[A-Za-z])", r"Q\2\3 ", cleaned)
    cleaned = re.sub(r"\bQuestion\s+(\d+)\s*:\s*", r"Question \1: ", cleaned, flags=re.IGNORECASE)

    # Fix common stray pipe/tilde artefacts outside expressions
    cleaned = re.sub(r"(?<!\S)[~`]+(?!\S)", "", cleaned)
    cleaned = _MULTI_SPACE_PATTERN.sub(" ", cleaned).strip()
    return cleaned


def clean_ocr_text(raw_text: Optional[str]) -> PostprocessedText:
    """Gently clean raw OCR output without altering factual or technical wording.

    Args:
        raw_text: Unmodified OCR or PDF-extracted text (None handled safely).

    Returns:
        ``PostprocessedText`` retaining ``raw_text`` alongside ``cleaned_text``.
    """
    original = "" if raw_text is None else str(raw_text)
    if not original.strip():
        return PostprocessedText(raw_text=original, cleaned_text="")

    corrections: List[str] = []
    text = original.replace("\r\n", "\n").replace("\r", "\n")
    if text != original:
        corrections.append("normalized_line_endings")

    no_ctrl = _CONTROL_CHARS_PATTERN.sub("", text)
    if no_ctrl != text:
        corrections.append("removed_control_characters")
        text = no_ctrl

    uni = _normalize_unicode_safe(text)
    if uni != text:
        corrections.append("normalized_typography_unicode")
        text = uni

    # Rejoin safe word wraps split across line breaks ("manage-\nment" -> "management")
    def _rejoin(match: re.Match[str]) -> str:
        return f"{match.group(1)}{match.group(2)}"

    rejoined, wrap_count = _HYPHEN_WRAP_PATTERN.subn(_rejoin, text)
    if wrap_count > 0:
        corrections.append(f"rejoined_hyphen_wraps({wrap_count})")
        text = rejoined

    raw_lines = text.split("\n")
    cleaned_lines: List[str] = []
    artefact_count = 0

    for rl in raw_lines:
        if not rl.strip():
            cleaned_lines.append("")
            continue
        if _is_artefact_line(rl):
            artefact_count += 1
            continue
        norm = _normalize_line_safe(rl)
        if norm:
            cleaned_lines.append(norm)

    if artefact_count > 0:
        corrections.append(f"removed_artefact_lines({artefact_count})")

    merged = "\n".join(cleaned_lines)
    collapsed = _MULTI_BLANK_LINES_PATTERN.sub("\n\n", merged).strip()
    if collapsed != merged.strip():
        corrections.append("collapsed_excess_blank_lines")

    paragraphs = [p.strip() for p in collapsed.split("\n\n") if p.strip()]
    non_empty_lines = [ln for ln in collapsed.split("\n") if ln.strip()]

    return PostprocessedText(
        raw_text=original,
        cleaned_text=collapsed,
        lines=non_empty_lines,
        paragraphs=paragraphs,
        corrections_applied=corrections,
    )
