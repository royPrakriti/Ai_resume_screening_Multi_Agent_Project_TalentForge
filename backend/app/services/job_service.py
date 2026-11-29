from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.exceptions import invalid_transition, not_found
from app.models import Application, Job, User
from app.models.enums import JobStatus, UserRole
from app.schemas.job import JobCreate, JobOut, JobUpdate, RequirementIn


def _number_requirements(requirements: list[RequirementIn]) -> list[dict]:
    """Assign IDs R1, R2, ... (the backend owns requirement IDs)."""
    return [
        {"id": f"R{index}", "text": item.text.strip(), "is_essential": item.is_essential}
        for index, item in enumerate(requirements, start=1)
    ]


def job_out(job: Job, application_count: int | None = None) -> JobOut:
    return JobOut(
        id=job.id, title=job.title, description=job.description, location=job.location,
        employment_type=job.employment_type, experience_level=job.experience_level,
        requirements=job.requirements, status=job.status, created_at=job.created_at,
        updated_at=job.updated_at, closed_at=job.closed_at, application_count=application_count,
    )


def application_count(db: Session, job_id: int) -> int:
    return db.scalar(select(func.count()).where(Application.job_id == job_id))


def is_recruiter(user: User | None) -> bool:
    return user is not None and user.role == UserRole.RECRUITER


def list_jobs(db: Session, user: User | None, status: str | None, search: str | None, page: int, page_size: int):
    query = select(Job)
    if is_recruiter(user):
        if status:
            query = query.where(Job.status == status)
    else:
        query = query.where(Job.status == JobStatus.OPEN)  # public and candidates see open jobs only
    if search:
        pattern = f"%{search.strip()}%"
        query = query.where(or_(Job.title.ilike(pattern), Job.description.ilike(pattern), Job.location.ilike(pattern)))

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    jobs = db.scalars(query.order_by(Job.created_at.desc(), Job.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    items = [job_out(job, application_count(db, job.id) if is_recruiter(user) else None) for job in jobs]
    return items, total


def get_job(db: Session, job_id: int, user: User | None) -> JobOut:
    job = db.get(Job, job_id)
    if job is None or (job.status != JobStatus.OPEN and not is_recruiter(user)):
        raise not_found("Job")
    return job_out(job, application_count(db, job.id) if is_recruiter(user) else None)


def create_job(db: Session, data: JobCreate) -> JobOut:
    job = Job(
        title=data.title.strip(), description=data.description.strip(), location=data.location,
        employment_type=data.employment_type, experience_level=data.experience_level,
        requirements=_number_requirements(data.requirements), status=JobStatus.OPEN,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job_out(job, 0)


def update_job(db: Session, job_id: int, data: JobUpdate) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise not_found("Job")
    changes = data.model_dump(exclude_unset=True)
    if "requirements" in changes and data.requirements is not None:
        # Earlier screening runs keep their own job snapshot, so history stays correct
        job.requirements = _number_requirements(data.requirements)
        changes.pop("requirements")
    for field, value in changes.items():
        if value is not None:
            setattr(job, field, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(job)
    return job_out(job, application_count(db, job.id))


def close_job(db: Session, job_id: int) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise not_found("Job")
    if job.status == JobStatus.CLOSED:
        raise invalid_transition("This job is already closed.")
    job.status = JobStatus.CLOSED
    job.closed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(job)
    return job_out(job, application_count(db, job.id))
