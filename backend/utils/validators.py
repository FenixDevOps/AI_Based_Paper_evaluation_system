"""Reusable domain validators for roles, rubrics, marks, and emails."""

from __future__ import annotations

import math
import re
from typing import Dict, List, Union

VALID_ROLES = {"teacher", "student"}
VALID_EXAM_STATUSES = {"upcoming", "active", "completed"}
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email_address(email: str) -> str:
    cleaned = email.strip().lower()
    if not _EMAIL_RE.match(cleaned):
        raise ValueError("Please provide a valid email address.")
    return cleaned


def validate_role(role: str) -> str:
    cleaned = role.strip().lower()
    if cleaned not in VALID_ROLES:
        raise ValueError("Role must be either 'teacher' or 'student'.")
    return cleaned


def normalize_rubric_to_dict(
    rubric: Union[Dict[str, Union[int, float]], List[Dict[str, object]]],
    max_marks: float,
) -> Dict[str, float]:
    """Normalize rubric input (dict or frontend list form) and validate sum == max_marks."""
    if not math.isfinite(max_marks) or max_marks <= 0:
        raise ValueError("Maximum marks must be a positive finite number.")

    normalized: Dict[str, float] = {}
    if isinstance(rubric, dict):
        for k, v in rubric.items():
            name = str(k).strip()
            if not name:
                raise ValueError("Rubric criterion name cannot be empty.")
            val = float(v)
            if not math.isfinite(val) or val <= 0:
                raise ValueError(f"Rubric marks for '{name}' must be positive.")
            normalized[name] = round(val, 2)
    elif isinstance(rubric, list):
        for item in rubric:
            name = str(item.get("criterion", item.get("name", ""))).strip()
            raw_val = item.get("maxMarks", item.get("max_marks", item.get("marks")))
            if not name:
                raise ValueError("Rubric criterion name cannot be empty.")
            if raw_val is None:
                raise ValueError(f"Rubric criterion '{name}' is missing marks.")
            val = float(raw_val)  # type: ignore[arg-type]
            if not math.isfinite(val) or val <= 0:
                raise ValueError(f"Rubric marks for '{name}' must be positive.")
            normalized[name] = round(val, 2)
    else:
        raise ValueError("Evaluation rubric must be a dictionary or list of criteria.")

    if not normalized:
        raise ValueError("Evaluation rubric must contain at least one criterion.")

    total = sum(normalized.values())
    if abs(total - float(max_marks)) > 1e-2:
        raise ValueError(
            f"Rubric criteria sum ({total:.2f}) must equal question maximum marks ({max_marks:.2f})."
        )
    return normalized


def calculate_grade(percentage: float) -> str:
    if percentage >= 90:
        return "A+"
    if percentage >= 80:
        return "A"
    if percentage >= 70:
        return "B+"
    if percentage >= 60:
        return "B"
    if percentage >= 50:
        return "C"
    if percentage >= 40:
        return "D"
    return "F"
