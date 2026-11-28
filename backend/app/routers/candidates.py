from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_db, require_candidate
from app.models import User
from app.schemas.candidate import CandidateProfileOut, CandidateProfileUpdate
from app.services import candidate_service

router = APIRouter(prefix="/candidates", tags=["Candidates"])


@router.get("/me", response_model=CandidateProfileOut)
def get_profile(user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    return candidate_service.get_my_profile(db, user)


@router.put("/me", response_model=CandidateProfileOut)
def update_profile(data: CandidateProfileUpdate, user: User = Depends(require_candidate),
                   db: Session = Depends(get_db)):
    return candidate_service.update_my_profile(db, user, data)
