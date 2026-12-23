"""End-to-end OCR + AI Evaluation trigger route (UUID-ready)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.pg_models import PgUser
from backend.schemas.result import EvaluateRequest, ResultResponse
from backend.services.evaluation_service import evaluate_submission
from backend.services.result_service import get_result_for_user, to_result_response
from backend.utils.security import get_current_user

router = APIRouter(tags=["Evaluation"])


@router.post("/evaluate", response_model=ResultResponse)
def trigger_evaluation(
    payload: EvaluateRequest,
    current_user: PgUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResultResponse:
    """Run existing Phase 3 OCR + Phase 1 AI Evaluation on an uploaded submission."""
    result = evaluate_submission(
        db=db,
        submission_id=payload.submission_id,
        requester=current_user,
        force_ocr=payload.force_ocr,
        dpi=payload.dpi,
    )
    loaded = get_result_for_user(db, result.id, current_user)
    return to_result_response(loaded)
