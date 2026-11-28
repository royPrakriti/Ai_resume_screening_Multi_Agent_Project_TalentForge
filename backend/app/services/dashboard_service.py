from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, aliased

from app.config import settings
from app.models import Application, Interview, InterviewEvent, Job, ScreeningResult
from app.models.enums import (
    ACTIVE_INTERVIEW_STATUSES,
    MISSED_INTERVIEW_STATUSES,
    ApplicationStatus,
    InterviewStatus,
    JobStatus,
)
from app.schemas.dashboard import ApplicationCounts, InterviewCounts, JobCounts, RecruiterDashboardOut


def _count(db: Session, *conditions, model=Application) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*conditions))


def recruiter_dashboard(db: Session) -> RecruiterDashboardOut:
    now = datetime.now(timezone.utc)
    latest = aliased(ScreeningResult, select(ScreeningResult).ext(distinct_on(ScreeningResult.application_id))
                     .order_by(ScreeningResult.application_id, ScreeningResult.run_number.desc()).subquery())

    by_status = dict(db.execute(select(Application.status, func.count()).group_by(Application.status)).all())
    by_category = dict(db.execute(select(latest.category, func.count()).where(latest.category.is_not(None))
                                  .group_by(latest.category)).all())
    by_priority = dict(db.execute(select(latest.priority, func.count()).where(latest.priority.is_not(None))
                                  .group_by(latest.priority)).all())
    screening_failed = db.scalar(select(func.count()).select_from(latest).where(latest.status == "failed"))
    stalled = _count(db, Application.status == ApplicationStatus.SCREENING,
                     Application.screening_attempts >= settings.MAX_SCREENING_ATTEMPTS)

    # Missed interviews still waiting for a recruiter decision (follow-up or close)
    newest = select(func.max(Interview.id)).group_by(Interview.application_id)
    missed_waiting = db.scalar(select(func.count()).select_from(Interview)
                               .join(Application, Application.id == Interview.application_id)
                               .where(Interview.status.in_(MISSED_INTERVIEW_STATUSES), Interview.id.in_(newest),
                                      Application.status == ApplicationStatus.INTERVIEWING))
    overdue = db.scalar(select(func.count(func.distinct(Interview.id))).select_from(Interview)
                        .join(InterviewEvent, InterviewEvent.interview_id == Interview.id)
                        .where(Interview.status == InterviewStatus.ACCEPTED,
                               InterviewEvent.event_type == "outcome_overdue"))

    return RecruiterDashboardOut(
        jobs=JobCounts(open=_count(db, Job.status == JobStatus.OPEN, model=Job),
                       closed=_count(db, Job.status == JobStatus.CLOSED, model=Job)),
        applications=ApplicationCounts(
            total=sum(by_status.values()),
            by_status={status.value: by_status.get(status.value, 0) for status in ApplicationStatus},
            by_category=by_category, by_priority=by_priority,
            screening_queued=by_status.get("submitted", 0) + by_status.get("rescreen_requested", 0),
            screening_in_progress=by_status.get("screening", 0) - stalled,
            screening_failed=screening_failed, screening_stalled=stalled,
        ),
        interviews=InterviewCounts(
            upcoming_7_days=_count(db, Interview.status.in_(ACTIVE_INTERVIEW_STATUSES), Interview.start_at >= now,
                                   Interview.start_at <= now + timedelta(days=7), model=Interview),
            pending_responses=_count(db, Interview.status == InterviewStatus.INVITED, Interview.start_at > now,
                                     model=Interview),
            missed_awaiting_action=missed_waiting,
            outcome_overdue=overdue,
        ),
    )
