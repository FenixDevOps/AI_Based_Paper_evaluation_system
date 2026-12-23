"""Results retrieval, teacher modification, and analytics routes."""

from __future__ import annotations

from typing import Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.result import ResultResponse, ResultUpdateRequest
from backend.services.result_service import (
    get_result_for_user,
    list_results_for_user,
    to_result_response,
    update_result_by_teacher,
)
from backend.utils.security import get_current_user, require_teacher

router = APIRouter(tags=["Results"])


@router.get("/results", response_model=List[ResultResponse])
def get_results(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ResultResponse]:
    items = list_results_for_user(db, current_user)
    return [to_result_response(r) for r in items]


@router.get("/results/{result_id}", response_model=ResultResponse)
def get_single_result(
    result_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResultResponse:
    res = get_result_for_user(db, result_id, current_user)
    return to_result_response(res)


@router.put("/results/{result_id}", response_model=ResultResponse)
def modify_result(
    result_id: int,
    payload: ResultUpdateRequest,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> ResultResponse:
    """Allow authorized teachers to modify marks, add comments, or approve results."""
    updated = update_result_by_teacher(db, result_id, teacher, payload)
    return to_result_response(updated)


@router.get("/analytics/summary")
def analytics_summary(
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> Dict[str, object]:
    """Compute live analytics aggregations from evaluated results owned by teacher."""
    results = list_results_for_user(db, teacher)

    bands = {"0–20%": 0, "21–40%": 0, "41–60%": 0, "61–80%": 0, "81–100%": 0}
    by_subject: Dict[str, List[float]] = {}
    by_exam: Dict[str, List[float]] = {}
    by_student: Dict[str, List[float]] = {}

    for r in results:
        pct = float(r.percentage)
        if pct <= 20:
            bands["0–20%"] += 1
        elif pct <= 40:
            bands["21–40%"] += 1
        elif pct <= 60:
            bands["41–60%"] += 1
        elif pct <= 80:
            bands["61–80%"] += 1
        else:
            bands["81–100%"] += 1

        subj = r.submission.examination.subject if r.submission and r.submission.examination else "Other"
        title = r.submission.examination.code if r.submission and r.submission.examination else "Exam"
        sname = r.submission.student.full_name.split()[0] if r.submission and r.submission.student else "Student"

        by_subject.setdefault(subj, []).append(pct)
        by_exam.setdefault(title, []).append(pct)
        by_student.setdefault(sname, []).append(pct)

    return {
        "total_results": len(results),
        "marks_distribution": [{"range": k, "count": v} for k, v in bands.items()],
        "subject_performance": [
            {
                "subject": k,
                "avgScore": round(sum(v) / len(v), 1),
                "passRate": round(sum(1 for x in v if x >= 40) / len(v) * 100.0, 1),
            }
            for k, v in by_subject.items()
        ],
        "exam_comparison": [
            {
                "exam": k,
                "average": round(sum(v) / len(v), 1),
                "highest": round(max(v), 1),
                "lowest": round(min(v), 1),
            }
            for k, v in by_exam.items()
        ],
        "student_performance": [
            {"student": k, "avgPct": round(sum(v) / len(v), 1)}
            for k, v in by_student.items()
        ],
    }
