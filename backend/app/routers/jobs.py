from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.dependencies import get_db, get_optional_user, require_recruiter
from app.models import User
from app.models.enums import JobStatus
from app.schemas.common import Page
from app.schemas.job import JobCreate, JobOut, JobUpdate
from app.services import job_service

router = APIRouter(prefix="/jobs", tags=["Jobs"])


@router.get("", response_model=Page[JobOut])
def list_jobs(status_filter: JobStatus | None = Query(default=None, alias="status"), search: str | None = None,
              page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
              user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)):
    """Public and candidates see open jobs; the recruiter sees all and may filter by status."""
    items, total = job_service.list_jobs(db, user, status_filter, search, page, page_size)
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: int, user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)):
    return job_service.get_job(db, job_id, user)


@router.post("", response_model=JobOut, status_code=status.HTTP_201_CREATED)
def create_job(data: JobCreate, _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    return job_service.create_job(db, data)


@router.patch("/{job_id}", response_model=JobOut)
def update_job(job_id: int, data: JobUpdate, _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    return job_service.update_job(db, job_id, data)


@router.post("/{job_id}/close", response_model=JobOut)
def close_job(job_id: int, _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    return job_service.close_job(db, job_id)
