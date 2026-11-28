from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_db, require_recruiter
from app.models import User
from app.schemas.dashboard import RecruiterDashboardOut
from app.services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/recruiter", response_model=RecruiterDashboardOut)
def recruiter_dashboard(_: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    return dashboard_service.recruiter_dashboard(db)
