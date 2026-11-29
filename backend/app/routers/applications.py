from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.dependencies import get_current_user, get_db, require_candidate, require_recruiter
from app.models import User
from app.models.enums import ApplicationStatus, RecommendationCategory, ReviewPriority
from app.schemas.application import ApplicationCandidateView, ApplicationDetail, ApplicationListItem
from app.schemas.common import Page
from app.services import application_service, resume_service

router = APIRouter(prefix="/applications", tags=["Applications"])


@router.post("", response_model=ApplicationCandidateView, status_code=status.HTTP_201_CREATED)
async def apply(job_id: int = Form(...), resume: UploadFile = File(...),
                user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    """Apply with a PDF or DOCX resume (max 15 MB). Screening happens in the background."""
    return await application_service.apply(db, user, job_id, resume)


@router.get("/mine", response_model=Page[ApplicationCandidateView])
def my_applications(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                    user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    items, total = application_service.list_mine(db, user, page, page_size)
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/mine/{application_id}", response_model=ApplicationCandidateView)
def my_application(application_id: int, user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    return application_service.get_mine(db, user, application_id)


@router.get("", response_model=Page[ApplicationListItem])
def list_applications(job_id: int | None = None, status_filter: ApplicationStatus | None = Query(None, alias="status"),
                      category: RecommendationCategory | None = None, priority: ReviewPriority | None = None,
                      search: str | None = None, sort: Literal["newest", "oldest", "priority"] = "newest",
                      page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                      _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    items, total = application_service.list_for_recruiter(db, job_id, status_filter, category, priority, search,
                                                           sort, page, page_size)
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/{application_id}", response_model=ApplicationDetail)
def application_detail(application_id: int, _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    return application_service.get_detail(db, application_id)


@router.get("/{application_id}/resume")
def download_resume(application_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Secure download: only the recruiter or the candidate who owns the application."""
    path, filename, content_type = resume_service.get_resume_file(db, user, application_id)
    return FileResponse(path, media_type=content_type, filename=filename)
