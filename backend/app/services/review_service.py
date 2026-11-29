"""Recruiter decisions. AI never rejects: only this explicit human action changes the outcome."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.exceptions import invalid_transition, not_found
from app.models import Application, Job, ReviewAction
from app.models.enums import ApplicationStatus, ReviewDecision
from app.schemas.review import ReviewActionOut, ReviewCreate, ReviewResult
from app.services import interview_service, notification_service
from app.services.screening_service import latest_run
from app.services.status_rules import change_application_status
from app.ai.workflow import workflow

NEW_STATUS = {
    ReviewDecision.PROCEED: ApplicationStatus.INTERVIEWING,
    ReviewDecision.HOLD: ApplicationStatus.ON_HOLD,
    ReviewDecision.DO_NOT_PROCEED: ApplicationStatus.NOT_PROCEEDING,
}


def submit_review(db: Session, application_id: int, data: ReviewCreate) -> ReviewResult:
    application = db.scalar(select(Application).where(Application.id == application_id).with_for_update())
    if application is None:
        raise not_found("Application")
    if application.status not in (ApplicationStatus.AWAITING_REVIEW, ApplicationStatus.ON_HOLD):
        raise invalid_transition("A decision can only be made while the application is awaiting review or on hold.")

    run = latest_run(db, application.id)
    review = ReviewAction(application_id=application.id, screening_result_id=run.id if run else None,
                          decision=data.decision, note=data.note)
    db.add(review)
    target = NEW_STATUS[data.decision]
    if application.status != target:  # HOLD while already on hold just records the action
        change_application_status(application, target)
    if data.decision == ReviewDecision.DO_NOT_PROCEED:
        job = db.get(Job, application.job_id)
        notification_service.notify(
            db, application.candidate_id, "application_not_selected", "Application update",
            f"Thank you for applying for {job.title}. We will not be moving forward with your application at this time.",
            f"application:{application.id}:not_selected", "/candidate/applications",
        )
    db.commit()
    db.refresh(review)
    result = ReviewResult(review=ReviewActionOut.model_validate(review), application_status=application.status)
    app_id = application.id
    db.close()  # don't hold a connection while the workflow (and possibly the AI) runs

    # HOLD: the workflow is already paused at recruiter_review, so it is not resumed
    if data.decision != ReviewDecision.HOLD:
        resumed = workflow.safe_resume(app_id, {"action": "review_decision"})
        if data.decision == ReviewDecision.PROCEED:
            result.slot_suggestions = interview_service.read_slot_suggestions(app_id) if resumed else None
    return result
