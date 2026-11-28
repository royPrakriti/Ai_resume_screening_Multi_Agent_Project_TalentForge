"""Screening history and re-screen requests (CONTRACTS.md sections 3.6 and 4.5)."""

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.config import settings
from app.exceptions import invalid_transition, not_found
from app.models import Application, ScreeningResult
from app.models.enums import ApplicationStatus
from app.schemas.screening import RescreenOut, ScreeningResultOut, ScreeningResultSummary
from app.services.status_rules import change_application_status


def is_stalled(application: Application) -> bool:
    return (application.status == ApplicationStatus.SCREENING
            and application.screening_attempts >= settings.MAX_SCREENING_ATTEMPTS)


def latest_run(db: Session, application_id: int) -> ScreeningResult | None:
    return db.scalar(select(ScreeningResult).where(ScreeningResult.application_id == application_id)
                     .order_by(ScreeningResult.run_number.desc()).limit(1))


def list_runs(db: Session, application_id: int) -> list[ScreeningResultSummary]:
    if db.get(Application, application_id) is None:
        raise not_found("Application")
    runs = db.scalars(select(ScreeningResult).where(ScreeningResult.application_id == application_id)
                      .order_by(ScreeningResult.run_number.desc())).all()
    return [
        ScreeningResultSummary(
            id=r.id, run_number=r.run_number, status=r.status, category=r.category, priority=r.priority,
            confidence=(r.report or {}).get("confidence"), created_at=r.created_at,
        )
        for r in runs
    ]


def get_run(db: Session, screening_id: int) -> ScreeningResultOut:
    run = db.get(ScreeningResult, screening_id)
    if run is None:
        raise not_found("Screening result")
    return ScreeningResultOut.model_validate(run)


def request_rescreen(db: Session, application_id: int) -> RescreenOut:
    """Recruiter action, not a review decision. The worker does the actual screening in the background."""
    application = db.scalar(select(Application).where(Application.id == application_id).with_for_update())
    if application is None:
        raise not_found("Application")
    allowed = application.status in (ApplicationStatus.AWAITING_REVIEW, ApplicationStatus.ON_HOLD) \
        or is_stalled(application)
    if not allowed:
        raise invalid_transition("Re-screening is only possible while awaiting review, on hold, or when stalled.")

    run_exists = db.scalar(select(exists().where(ScreeningResult.application_id == application.id,
                                                 ScreeningResult.run_number == application.requested_screening_run)))
    if run_exists:
        application.requested_screening_run += 1  # a new run; earlier runs are never touched
    application.screening_attempts = 0
    application.last_screening_error = None
    change_application_status(application, ApplicationStatus.RESCREEN_REQUESTED)
    db.commit()
    return RescreenOut(application_id=application.id, status=application.status,
                       requested_run=application.requested_screening_run)
