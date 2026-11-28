from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_db, require_recruiter
from app.models import User
from app.schemas.review import ReviewCreate, ReviewResult
from app.services import review_service

router = APIRouter(tags=["Reviews"])


@router.post("/applications/{application_id}/review", response_model=ReviewResult)
def review(application_id: int, data: ReviewCreate, _: User = Depends(require_recruiter),
           db: Session = Depends(get_db)):
    """Explicit human decision: proceed, hold or do_not_proceed."""
    return review_service.submit_review(db, application_id, data)
