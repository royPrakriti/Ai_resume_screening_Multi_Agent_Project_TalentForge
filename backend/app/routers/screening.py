from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.dependencies import get_db, require_recruiter
from app.models import User
from app.schemas.screening import RescreenOut, ScreeningResultOut, ScreeningResultSummary
from app.services import screening_service

router = APIRouter(tags=["Screening"])


@router.get("/applications/{application_id}/screenings", response_model=list[ScreeningResultSummary])
def screening_history(application_id: int, _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    return screening_service.list_runs(db, application_id)


@router.get("/screenings/{screening_id}", response_model=ScreeningResultOut)
def screening_report(screening_id: int, _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    return screening_service.get_run(db, screening_id)


@router.post("/applications/{application_id}/rescreen", response_model=RescreenOut,
             status_code=status.HTTP_202_ACCEPTED)
def rescreen(application_id: int, _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    """A new screening run is created by the background worker. Earlier runs are kept."""
    return screening_service.request_rescreen(db, application_id)
