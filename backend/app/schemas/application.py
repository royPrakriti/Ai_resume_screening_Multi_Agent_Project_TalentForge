from datetime import datetime

from pydantic import BaseModel

from app.schemas.candidate import CandidateProfileOut
from app.schemas.common import JobRef
from app.schemas.interview import InterviewOut
from app.schemas.job import JobOut
from app.schemas.review import ReviewActionOut
from app.schemas.screening import ScreeningResultOut


class ApplicationCandidateView(BaseModel):
    """What a candidate sees: no AI data and no internal statuses."""

    id: int
    job: JobRef
    stage: str
    resume_filename: str | None
    created_at: datetime
    updated_at: datetime


class CandidateRef(BaseModel):
    id: int
    full_name: str
    email: str


class ApplicationListItem(BaseModel):
    id: int
    candidate: CandidateRef
    job: JobRef
    status: str
    category: str | None
    priority: str | None
    latest_screening_status: str | None
    essential_coverage: str | None
    tier1_employers: list[str] = []  # only used to order candidates with the same priority
    created_at: datetime
    updated_at: datetime


class ResumeInfo(BaseModel):
    original_filename: str
    size_bytes: int
    uploaded_at: datetime


class ScreeningState(BaseModel):
    requested_run: int
    attempts: int
    max_attempts: int
    stalled: bool
    last_error: str | None


class ApplicationDetail(BaseModel):
    id: int
    status: str
    follow_up_count: int
    candidate: CandidateProfileOut
    job: JobOut
    resume: ResumeInfo | None
    latest_screening: ScreeningResultOut | None
    screening_run_count: int
    screening_state: ScreeningState
    reviews: list[ReviewActionOut]
    interviews: list[InterviewOut]
    pending_step: str
    created_at: datetime
    updated_at: datetime
