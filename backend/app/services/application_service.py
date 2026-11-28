"""Applications: apply with a resume, candidate views, recruiter list and detail."""

from fastapi import UploadFile
from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, aliased

from app.config import settings
from app.exceptions import AppError, not_found
from app.models import Application, CandidateProfile, Job, Resume, ReviewAction, ScreeningResult, User
from app.models.enums import ApplicationStatus, JobStatus
from app.schemas.application import (
    ApplicationCandidateView,
    ApplicationDetail,
    ApplicationListItem,
    CandidateRef,
    ResumeInfo,
    ScreeningState,
)
from app.schemas.common import JobRef
from app.schemas.review import ReviewActionOut
from app.schemas.screening import ScreeningResultOut
from app.services import candidate_service, interview_service, job_service, notification_service, resume_service
from app.services.screening_service import is_stalled, latest_run
from app.services.status_rules import candidate_stage
from app.utils import storage


# ------------------------------------------------ apply ------------------------------------------------

async def apply(db: Session, user: User, job_id: int, upload: UploadFile) -> ApplicationCandidateView:
    job = db.get(Job, job_id)
    if job is None:
        raise not_found("Job")
    if job.status != JobStatus.OPEN:
        raise AppError(409, "JOB_CLOSED", "This job is no longer accepting applications.")
    if db.scalar(select(Application.id).where(Application.candidate_id == user.id, Application.job_id == job_id)):
        raise AppError(409, "APPLICATION_ALREADY_EXISTS", "You have already applied to this job.")

    content = await resume_service.read_upload(upload)
    prepared = resume_service.prepare_resume(upload.filename, content)  # validates, extracts, stores

    application = Application(candidate_id=user.id, job_id=job.id, status=ApplicationStatus.SUBMITTED)
    db.add(application)
    try:
        db.flush()
        db.add(Resume(application_id=application.id, original_filename=prepared.original_filename,
                      stored_filename=prepared.stored_filename, content_type=prepared.content_type,
                      size_bytes=prepared.size_bytes, sha256=prepared.sha256,
                      extracted_text=prepared.extracted_text))
        notification_service.notify(
            db, user.id, "application_received", "Application received",
            f"We received your application for {job.title}. We will let you know about next steps.",
            f"application:{application.id}:received", "/candidate/applications",
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        storage.delete_resume(prepared.stored_filename)  # don't leave an orphaned file behind
        raise AppError(409, "APPLICATION_ALREADY_EXISTS", "You have already applied to this job.")
    except Exception:
        db.rollback()
        storage.delete_resume(prepared.stored_filename)
        raise
    db.refresh(application)
    # The request ends here: the background worker screens the resume (CONTRACTS.md section 9)
    return candidate_view(db, application)


# ------------------------------------------------ candidate ------------------------------------------------

def candidate_view(db: Session, application: Application) -> ApplicationCandidateView:
    job = db.get(Job, application.job_id)
    filename = db.scalar(select(Resume.original_filename).where(Resume.application_id == application.id))
    return ApplicationCandidateView(
        id=application.id, job=JobRef(id=job.id, title=job.title), stage=candidate_stage(application.status),
        resume_filename=filename, created_at=application.created_at, updated_at=application.updated_at,
    )


def list_mine(db: Session, user: User, page: int, page_size: int):
    query = select(Application).where(Application.candidate_id == user.id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(Application.created_at.desc()).offset((page - 1) * page_size)
                      .limit(page_size)).all()
    return [candidate_view(db, a) for a in rows], total


def get_mine(db: Session, user: User, application_id: int) -> ApplicationCandidateView:
    application = db.get(Application, application_id)
    if application is None or application.candidate_id != user.id:
        raise not_found("Application")
    return candidate_view(db, application)


# ------------------------------------------------ recruiter ------------------------------------------------

def _latest_runs_subquery():
    """One row per application: its newest screening run (PostgreSQL DISTINCT ON)."""
    return (select(ScreeningResult)
            .ext(distinct_on(ScreeningResult.application_id))
            .order_by(ScreeningResult.application_id, ScreeningResult.run_number.desc())
            .subquery())


def list_for_recruiter(db: Session, job_id: int | None, status: str | None, category: str | None,
                       priority: str | None, search: str | None, sort: str, page: int, page_size: int):
    latest = aliased(ScreeningResult, _latest_runs_subquery())
    query = (select(Application, User, Job, latest)
             .join(User, User.id == Application.candidate_id)
             .join(Job, Job.id == Application.job_id)
             .outerjoin(latest, latest.application_id == Application.id))
    if job_id:
        query = query.where(Application.job_id == job_id)
    if status:
        query = query.where(Application.status == status)
    if category:
        query = query.where(latest.category == category)
    if priority:
        query = query.where(latest.priority == priority)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.where(or_(User.full_name.ilike(pattern), User.email.ilike(pattern)))

    if sort == "oldest":
        query = query.order_by(Application.created_at.asc())
    elif sort == "priority":
        rank = case((latest.priority == "high", 1), (latest.priority == "medium", 2),
                    (latest.priority == "low", 3), else_=4)
        # Within the SAME priority, candidates with tier-1 employer experience come first.
        # Only count the value when it really is a JSON list (older runs may have no list or a null value).
        tier1_value = latest.recommendation["tier1_employers"]
        has_tier1 = case((func.jsonb_typeof(tier1_value) == "array",
                          func.jsonb_array_length(tier1_value) > 0), else_=False)
        query = query.order_by(rank, has_tier1.desc(), Application.created_at.asc())
    else:
        query = query.order_by(Application.created_at.desc())

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.offset((page - 1) * page_size).limit(page_size)).all()
    items = []
    for application, user, job, run in rows:
        coverage = ((run.report or {}).get("coverage") if run else None) or None
        items.append(ApplicationListItem(
            id=application.id, candidate=CandidateRef(id=user.id, full_name=user.full_name, email=user.email),
            job=JobRef(id=job.id, title=job.title), status=application.status,
            category=run.category if run else None, priority=run.priority if run else None,
            latest_screening_status=run.status if run else None,
            tier1_employers=_tier1_list(run),
            essential_coverage=(f"{coverage['essential_met']}/{coverage['essential_total']}" if coverage else None),
            created_at=application.created_at, updated_at=application.updated_at,
        ))
    return items, total


def _tier1_list(run) -> list[str]:
    """Tier-1 employers saved on a run, or [] for older runs or unexpected values."""
    value = run.recommendation.get("tier1_employers") if run and isinstance(run.recommendation, dict) else None
    return [str(v) for v in value] if isinstance(value, list) else []


def pending_step(db: Session, application: Application) -> str:
    """CONTRACTS.md section 7.5 — derived from the database only."""
    status = application.status
    if status in (ApplicationStatus.SUBMITTED, ApplicationStatus.RESCREEN_REQUESTED, ApplicationStatus.SCREENING):
        return "screening"
    if status in (ApplicationStatus.AWAITING_REVIEW, ApplicationStatus.ON_HOLD):
        return "review"
    if status == ApplicationStatus.INTERVIEWING:
        return "interview_event" if interview_service.active_interview(db, application.id) else "confirm_slot"
    return "none"


def get_detail(db: Session, application_id: int) -> ApplicationDetail:
    application = db.get(Application, application_id)
    if application is None:
        raise not_found("Application")
    user = db.get(User, application.candidate_id)
    job = db.get(Job, application.job_id)
    resume = db.scalar(select(Resume).where(Resume.application_id == application.id))
    run = latest_run(db, application.id)
    reviews = db.scalars(select(ReviewAction).where(ReviewAction.application_id == application.id)
                         .order_by(ReviewAction.id.desc())).all()
    interviews = interview_service.list_interviews(db, None, None, None, None, None, application.id, 1, 100)[0]
    return ApplicationDetail(
        id=application.id, status=application.status, follow_up_count=application.follow_up_count,
        candidate=candidate_service.profile_out(user, db.get(CandidateProfile, user.id)),
        job=job_service.job_out(job, job_service.application_count(db, job.id)),
        resume=ResumeInfo(original_filename=resume.original_filename, size_bytes=resume.size_bytes,
                          uploaded_at=resume.created_at) if resume else None,
        latest_screening=ScreeningResultOut.model_validate(run) if run else None,
        screening_run_count=db.scalar(select(func.count()).where(ScreeningResult.application_id == application.id)),
        screening_state=ScreeningState(
            requested_run=application.requested_screening_run, attempts=application.screening_attempts,
            max_attempts=settings.MAX_SCREENING_ATTEMPTS, stalled=is_stalled(application),
            last_error=application.last_screening_error,
        ),
        reviews=[ReviewActionOut.model_validate(r) for r in reviews],
        interviews=interviews,
        pending_step=pending_step(db, application),
        created_at=application.created_at, updated_at=application.updated_at,
    )
