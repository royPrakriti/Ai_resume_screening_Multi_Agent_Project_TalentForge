"""Interview scheduling, responses, outcomes, follow-ups and the worker's time checks.

Rules (CONTRACTS.md sections 4 and 6.5):
- Every change happens in ONE transaction, with rows locked in a fixed order: application, then interview.
- The database is changed and committed FIRST; only then is the LangGraph workflow resumed.
- Only a request that actually changed something resumes the workflow.
"""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import exists, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.workflow import workflow
from app.config import settings
from app.database import SessionLocal
from app.exceptions import AppError, invalid_transition, not_found
from app.models import Application, Interview, InterviewEvent, Job, User
from app.models.enums import (
    ACTIVE_INTERVIEW_STATUSES,
    MISSED_INTERVIEW_STATUSES,
    ApplicationStatus,
    EventActor,
    InterviewAttemptType,
    InterviewOutcome,
    InterviewResponse,
    InterviewStatus,
)
from app.schemas.common import IdName, JobRef
from app.schemas.interview import (
    InterviewCandidateView,
    InterviewCreate,
    InterviewDetail,
    InterviewEventOut,
    InterviewOut,
    SlotSuggestionsOut,
)
from app.services import availability_service, notification_service
from app.services.status_rules import change_application_status, change_interview_status

logger = logging.getLogger(__name__)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------ queries ------------------------------------------------

def latest_interview(db: Session, application_id: int) -> Interview | None:
    return db.scalar(select(Interview).where(Interview.application_id == application_id)
                     .order_by(Interview.id.desc()).limit(1))


def active_interview(db: Session, application_id: int) -> Interview | None:
    return db.scalar(select(Interview).where(Interview.application_id == application_id,
                                             Interview.status.in_(ACTIVE_INTERVIEW_STATUSES)))


def follow_up_eligible(db: Session, interview: Interview, application: Application) -> bool:
    """CONTRACTS.md section 4.4 — deterministic, never decided by AI."""
    latest = latest_interview(db, application.id)
    return (
        interview.status in MISSED_INTERVIEW_STATUSES
        and latest is not None and latest.id == interview.id
        and application.status == ApplicationStatus.INTERVIEWING
        and application.follow_up_count == 0
    )


def _has_overdue_event(db: Session, interview_id: int) -> bool:
    return bool(db.scalar(select(exists().where(InterviewEvent.interview_id == interview_id,
                                               InterviewEvent.event_type == "outcome_overdue"))))


def _lock_application(db: Session, application_id: int) -> Application:
    application = db.scalar(select(Application).where(Application.id == application_id).with_for_update())
    if application is None:
        raise not_found("Application")
    return application


def _lock_interview(db: Session, interview_id: int) -> Interview:
    interview = db.scalar(select(Interview).where(Interview.id == interview_id).with_for_update())
    if interview is None:
        raise not_found("Interview")
    return interview


def _lock_application_then_interview(db: Session, interview_id: int) -> tuple[Application, Interview]:
    application_id = db.scalar(select(Interview.application_id).where(Interview.id == interview_id))
    if application_id is None:
        raise not_found("Interview")
    application = _lock_application(db, application_id)
    return application, _lock_interview(db, interview_id)


def _add_event(db: Session, interview: Interview, event_type: str, actor: str,
               from_status: str | None, to_status: str | None, details: dict | None = None) -> None:
    db.add(InterviewEvent(interview_id=interview.id, event_type=event_type, actor=actor,
                          from_status=from_status, to_status=to_status, details=details or {}))


def _when(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC")


def _resume(db: Session, application_id: int, value: dict) -> bool:
    """Resume the workflow after a committed change, then refresh the session so the
    response includes anything the workflow wrote (for example Agent 3's note)."""
    resumed = workflow.safe_resume(application_id, value)
    db.expire_all()
    return resumed


# ------------------------------------------------ views ------------------------------------------------

def interview_out(db: Session, interview: Interview) -> InterviewOut:
    application = db.get(Application, interview.application_id)
    candidate = db.get(User, application.candidate_id)
    job = db.get(Job, application.job_id)
    return InterviewOut(
        id=interview.id, application_id=application.id,
        candidate=IdName(id=candidate.id, full_name=candidate.full_name),
        job=JobRef(id=job.id, title=job.title),
        attempt_type=interview.attempt_type, previous_interview_id=interview.previous_interview_id,
        status=interview.status, start_at=interview.start_at, end_at=interview.end_at,
        meeting_details=interview.meeting_details, invited_at=interview.invited_at,
        responded_at=interview.responded_at, outcome_at=interview.outcome_at, cancelled_at=interview.cancelled_at,
        follow_up_eligible=follow_up_eligible(db, interview, application),
        outcome_overdue=interview.status == InterviewStatus.ACCEPTED and _has_overdue_event(db, interview.id),
    )


def interview_detail(db: Session, interview_id: int) -> InterviewDetail:
    interview = db.get(Interview, interview_id)
    if interview is None:
        raise not_found("Interview")
    events = db.scalars(select(InterviewEvent).where(InterviewEvent.interview_id == interview.id)
                        .order_by(InterviewEvent.id)).all()
    return InterviewDetail(
        **interview_out(db, interview).model_dump(),
        cancel_reason=interview.cancel_reason, outcome_notes=interview.outcome_notes,
        ai_tracking_note=interview.ai_tracking_note,
        events=[InterviewEventOut(id=e.id, event_type=e.event_type, actor=e.actor, from_status=e.from_status,
                                  to_status=e.to_status, details=e.details, created_at=e.created_at) for e in events],
    )


def candidate_view(db: Session, interview: Interview) -> InterviewCandidateView:
    application = db.get(Application, interview.application_id)
    job = db.get(Job, application.job_id)
    return InterviewCandidateView(
        id=interview.id, job=JobRef(id=job.id, title=job.title), attempt_type=interview.attempt_type,
        status=interview.status, start_at=interview.start_at, end_at=interview.end_at,
        meeting_details=interview.meeting_details, invited_at=interview.invited_at,
        responded_at=interview.responded_at,
        can_respond=interview.status == InterviewStatus.INVITED and now_utc() < interview.start_at,
    )


def list_interviews(db: Session, status: str | None, pending: bool | None, missed: bool | None,
                    start: datetime | None, end: datetime | None, application_id: int | None,
                    page: int, page_size: int):
    query = select(Interview)
    if status:
        query = query.where(Interview.status == status)
    if pending:
        query = query.where(Interview.status.in_(ACTIVE_INTERVIEW_STATUSES))
    if missed:
        query = query.where(Interview.status.in_(MISSED_INTERVIEW_STATUSES))
    if start:
        query = query.where(Interview.start_at >= start)
    if end:
        query = query.where(Interview.start_at <= end)
    if application_id:
        query = query.where(Interview.application_id == application_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(Interview.start_at.desc(), Interview.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return [interview_out(db, i) for i in rows], total


def list_my_interviews(db: Session, user: User, pending: bool | None) -> list[InterviewCandidateView]:
    query = select(Interview).join(Application, Application.id == Interview.application_id) \
        .where(Application.candidate_id == user.id)
    if pending:
        query = query.where(Interview.status.in_(ACTIVE_INTERVIEW_STATUSES))
    return [candidate_view(db, i) for i in db.scalars(query.order_by(Interview.start_at.desc())).all()]


# ------------------------------------------- slot suggestions -------------------------------------------

def _require_waiting_for_slot(db: Session, application_id: int) -> Application:
    application = db.get(Application, application_id)
    if application is None:
        raise not_found("Application")
    if application.status != ApplicationStatus.INTERVIEWING or active_interview(db, application_id):
        raise invalid_transition("This application is not waiting for an interview slot.")
    return application


def read_slot_suggestions(application_id: int) -> SlotSuggestionsOut:
    """Read suggestions from the paused workflow (the confirm_slot interrupt payload)."""
    node, payload = workflow.pending_interrupt(application_id)
    if node == "confirm_slot" and payload:
        return SlotSuggestionsOut(application_id=application_id, **payload)
    return SlotSuggestionsOut(application_id=application_id, purpose=None, source="none", generated_at=None,
                              suggestions=[], message="Suggestions are not ready. Use refresh to prepare them.")


def get_slot_suggestions(db: Session, application_id: int) -> SlotSuggestionsOut:
    _require_waiting_for_slot(db, application_id)
    return read_slot_suggestions(application_id)


def refresh_slot_suggestions(db: Session, application_id: int) -> SlotSuggestionsOut:
    _require_waiting_for_slot(db, application_id)
    db.close()  # release the connection while the workflow (and possibly the AI) runs
    workflow.safe_resume(application_id, {"action": "refresh"})
    return read_slot_suggestions(application_id)


# --------------------------------------- recruiter scheduling actions ---------------------------------------

def create_interview(db: Session, application_id: int, data: InterviewCreate) -> InterviewOut:
    """Book an initial or rescheduled interview (follow-ups use create_follow_up)."""
    now = now_utc()
    application = _lock_application(db, application_id)
    if application.status != ApplicationStatus.INTERVIEWING:
        raise invalid_transition("Interviews can only be scheduled for applications in the interview stage.")
    if active_interview(db, application.id):
        raise invalid_transition("This application already has an active interview.")

    latest = latest_interview(db, application.id)
    if latest is None:
        attempt, previous_id = InterviewAttemptType.INITIAL, None
    elif latest.status == InterviewStatus.RESCHEDULED:
        attempt, previous_id = InterviewAttemptType.RESCHEDULE, latest.id
    elif latest.status in MISSED_INTERVIEW_STATUSES:
        raise invalid_transition("The last interview was missed. Use the follow-up action instead.")
    else:
        raise invalid_transition("A new interview cannot be scheduled for this application.")

    slot = availability_service.lock_free_slot(db, data.slot_id, now)
    interview = Interview(
        application_id=application.id, slot_id=slot.id, attempt_type=attempt, previous_interview_id=previous_id,
        status=InterviewStatus.INVITED, start_at=slot.start_at, end_at=slot.end_at,
        meeting_details=data.meeting_details.strip(), invited_at=now,
    )
    db.add(interview)
    try:
        db.flush()
    except IntegrityError:  # someone booked the same slot a moment earlier
        db.rollback()
        raise AppError(409, "SLOT_ALREADY_BOOKED", "This interview slot has already been booked.")

    _add_event(db, interview, "created", EventActor.RECRUITER, None, InterviewStatus.INVITED,
               {"attempt_type": attempt, "slot_id": slot.id})
    job = db.get(Job, application.job_id)
    notification_service.notify(
        db, application.candidate_id, "interview_invited", "Interview invitation",
        f"You are invited to interview for {job.title} on {_when(interview.start_at)}. Please accept or decline.",
        f"interview:{interview.id}:invited", "/candidate/interviews",
    )
    db.commit()
    _resume(db, application.id, {"action": "interview_created", "interview_id": interview.id})
    return interview_out(db, interview)


def create_follow_up(db: Session, interview_id: int, data: InterviewCreate) -> InterviewOut:
    """The one allowed follow-up after a missed interview. The database enforces the limit too."""
    now = now_utc()
    application, missed = _lock_application_then_interview(db, interview_id)
    if application.follow_up_count >= 1:
        raise AppError(409, "FOLLOW_UP_LIMIT_REACHED", "The one allowed follow-up has already been used.")
    if not follow_up_eligible(db, missed, application):
        raise AppError(409, "FOLLOW_UP_NOT_ALLOWED",
                       "A follow-up is only possible for the latest interview, when it was missed.")

    slot = availability_service.lock_free_slot(db, data.slot_id, now)
    application.follow_up_count += 1
    interview = Interview(
        application_id=application.id, slot_id=slot.id, attempt_type=InterviewAttemptType.FOLLOW_UP,
        previous_interview_id=missed.id, status=InterviewStatus.INVITED, start_at=slot.start_at,
        end_at=slot.end_at, meeting_details=data.meeting_details.strip(), invited_at=now,
    )
    db.add(interview)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "SLOT_ALREADY_BOOKED", "This slot was just booked, or a follow-up already exists.")

    _add_event(db, missed, "follow_up_created", EventActor.RECRUITER, missed.status, missed.status,
               {"follow_up_interview_id": interview.id})
    _add_event(db, interview, "created", EventActor.RECRUITER, None, InterviewStatus.INVITED,
               {"attempt_type": "follow_up", "slot_id": slot.id})
    job = db.get(Job, application.job_id)
    notification_service.notify(
        db, application.candidate_id, "follow_up_invited", "New interview time offered",
        f"We have offered you a new interview time for {job.title} on {_when(interview.start_at)}. "
        f"Please accept or decline.",
        f"interview:{interview.id}:invited", "/candidate/interviews",
    )
    db.commit()
    _resume(db, application.id, {"action": "interview_created", "interview_id": interview.id})
    return interview_out(db, interview)


def close_application(db: Session, application_id: int, reason: str | None) -> int:
    """Recruiter closes an application in the interview stage without (another) interview."""
    application = _lock_application(db, application_id)
    if application.status != ApplicationStatus.INTERVIEWING or active_interview(db, application.id):
        raise invalid_transition("Only an interview-stage application without an active interview can be closed.")
    _close(db, application, reason or "Closed by recruiter.")
    db.commit()
    _resume(db, application.id, {"action": "close"})
    return application.id


def _close(db: Session, application: Application, reason: str) -> None:
    change_application_status(application, ApplicationStatus.CLOSED)
    job = db.get(Job, application.job_id)
    notification_service.notify(
        db, application.candidate_id, "application_closed", "Application closed",
        f"Your application for {job.title} has been closed.",
        f"application:{application.id}:closed", "/candidate/applications",
    )
    logger.info("Application %s closed: %s", application.id, reason)


def _handle_missed(db: Session, application: Application, interview: Interview) -> None:
    """Called in the same transaction that marks an interview expired or no_show (section 4.3)."""
    eligible = follow_up_eligible(db, interview, application)
    job = db.get(Job, application.job_id)
    what = "did not respond before it started" if interview.status == InterviewStatus.EXPIRED else "did not attend"
    extra = "One follow-up interview can be offered." if eligible else "No follow-up is available, so the application was closed."
    notification_service.notify_recruiter(
        db, "interview_missed", "Missed interview",
        f"The candidate for {job.title} {what} ({_when(interview.start_at)}). {extra}",
        f"interview:{interview.id}:missed", f"/recruiter/applications/{application.id}",
    )
    if not eligible:
        _close(db, application, "Missed interview and no follow-up available.")


def record_outcome(db: Session, interview_id: int, outcome: str, notes: str | None) -> InterviewDetail:
    application, interview = _lock_application_then_interview(db, interview_id)
    if interview.status != InterviewStatus.ACCEPTED:
        raise invalid_transition("An outcome can only be recorded for an accepted interview.")
    if now_utc() < interview.start_at:
        raise AppError(409, "INTERVIEW_NOT_STARTED", "The interview has not started yet.")

    new_status = InterviewStatus.COMPLETED if outcome == InterviewOutcome.COMPLETED else InterviewStatus.NO_SHOW
    old = change_interview_status(interview, new_status)
    interview.outcome_at = now_utc()
    interview.outcome_notes = notes
    _add_event(db, interview, new_status, EventActor.RECRUITER, old, new_status)
    if new_status == InterviewStatus.COMPLETED:
        change_application_status(application, ApplicationStatus.COMPLETED)
    else:
        _handle_missed(db, application, interview)
    db.commit()
    _resume(db, application.id, {"event": new_status, "interview_id": interview.id})
    return interview_detail(db, interview.id)


def cancel_interview(db: Session, interview_id: int, reason: str) -> InterviewDetail:
    application, interview = _lock_application_then_interview(db, interview_id)
    old = change_interview_status(interview, InterviewStatus.CANCELLED)
    interview.cancelled_at = now_utc()
    interview.cancel_reason = reason
    _add_event(db, interview, "cancelled", EventActor.RECRUITER, old, InterviewStatus.CANCELLED, {"reason": reason})
    job = db.get(Job, application.job_id)
    notification_service.notify(
        db, application.candidate_id, "interview_cancelled", "Interview cancelled",
        f"Your interview for {job.title} on {_when(interview.start_at)} has been cancelled.",
        f"interview:{interview.id}:cancelled", "/candidate/interviews",
    )
    _close(db, application, f"Interview cancelled: {reason}")
    db.commit()
    _resume(db, application.id, {"event": "cancelled", "interview_id": interview.id})
    return interview_detail(db, interview.id)


def reschedule_interview(db: Session, interview_id: int, reason: str) -> SlotSuggestionsOut:
    application, interview = _lock_application_then_interview(db, interview_id)
    old = change_interview_status(interview, InterviewStatus.RESCHEDULED)
    _add_event(db, interview, "rescheduled", EventActor.RECRUITER, old, InterviewStatus.RESCHEDULED, {"reason": reason})
    job = db.get(Job, application.job_id)
    notification_service.notify(
        db, application.candidate_id, "interview_rescheduled", "Interview being rescheduled",
        f"Your interview for {job.title} on {_when(interview.start_at)} will be rescheduled. "
        f"You will receive a new invitation.",
        f"interview:{interview.id}:rescheduled", "/candidate/interviews",
    )
    db.commit()
    application_id = application.id
    db.close()
    if not workflow.safe_resume(application_id, {"event": "rescheduled", "interview_id": interview_id}):
        return SlotSuggestionsOut(application_id=application_id, purpose="reschedule", source="none",
                                  generated_at=None, suggestions=[],
                                  message="Suggestions could not be prepared. Use refresh.")
    return read_slot_suggestions(application_id)


# --------------------------------------------- candidate actions ---------------------------------------------

def respond(db: Session, user: User, interview_id: int, response: str) -> InterviewCandidateView:
    owner = db.scalar(select(Application.candidate_id).join(Interview, Interview.application_id == Application.id)
                      .where(Interview.id == interview_id))
    if owner is None or owner != user.id:
        raise not_found("Interview")  # never reveal other candidates' interviews

    application, interview = _lock_application_then_interview(db, interview_id)
    target = InterviewStatus.ACCEPTED if response == InterviewResponse.ACCEPT else InterviewStatus.DECLINED
    if interview.status == target:
        db.rollback()
        return candidate_view(db, interview)  # same answer again: no change, no workflow resume
    if interview.status != InterviewStatus.INVITED:
        raise invalid_transition("You have already responded to this invitation, or it is no longer open.")
    if now_utc() >= interview.start_at:
        raise AppError(409, "RESPONSE_DEADLINE_PASSED", "This interview has already started.")

    old = change_interview_status(interview, target)
    interview.responded_at = now_utc()
    _add_event(db, interview, target, EventActor.CANDIDATE, old, target)
    job = db.get(Job, application.job_id)
    notification_service.notify_recruiter(
        db, f"interview_{target}", f"Interview {target}",
        f"{user.full_name} {target} the interview for {job.title} on {_when(interview.start_at)}.",
        f"interview:{interview.id}:{target}", f"/recruiter/applications/{application.id}",
    )
    if target == InterviewStatus.DECLINED:
        _close(db, application, "Candidate declined the interview.")
    db.commit()
    _resume(db, application.id, {"event": target, "interview_id": interview.id})
    return candidate_view(db, interview)


# ------------------------------------------- worker time checks (section 9) -------------------------------------------

def expire_due_invitations(now: datetime | None = None) -> list[int]:
    """9.8: invitations still unanswered at their start time become 'expired'. Returns expired interview IDs."""
    now = now or now_utc()
    with SessionLocal() as db:
        candidates = db.execute(select(Interview.id, Interview.application_id)
                                .where(Interview.status == InterviewStatus.INVITED, Interview.start_at <= now)).all()
    expired = []
    for interview_id, application_id in candidates:
        try:
            with SessionLocal() as db:
                application = db.scalar(select(Application).where(Application.id == application_id)
                                        .with_for_update(skip_locked=True))
                if application is None:
                    continue  # someone is changing it right now; the next check looks again
                interview = _lock_interview(db, interview_id)
                if interview.status != InterviewStatus.INVITED or interview.start_at > now:
                    db.rollback()
                    continue  # re-check after locking: the candidate may have just answered
                old = change_interview_status(interview, InterviewStatus.EXPIRED)
                db.execute(insert(InterviewEvent).values(
                    interview_id=interview.id, event_type="expired", actor=EventActor.SYSTEM,
                    from_status=old, to_status=InterviewStatus.EXPIRED, details={},
                ).on_conflict_do_nothing(index_elements=["interview_id", "event_type"],
                                         index_where=text("event_type IN ('expired', 'outcome_overdue')")))
                _handle_missed(db, application, interview)
                db.commit()
            expired.append(interview_id)
            workflow.safe_resume(application_id, {"event": "expired", "interview_id": interview_id})
        except Exception:
            logger.exception("Expiring interview %s failed", interview_id)
    return expired


def mark_overdue_outcomes(now: datetime | None = None) -> list[int]:
    """9.9: accepted interviews with no outcome 30 min after the end get ONE overdue event + notification."""
    now = now or now_utc()
    grace = timedelta(minutes=settings.OUTCOME_GRACE_MINUTES)
    with SessionLocal() as db:
        overdue_event = select(InterviewEvent.id).where(InterviewEvent.interview_id == Interview.id,
                                                        InterviewEvent.event_type == "outcome_overdue")
        candidate_ids = db.scalars(select(Interview.id).where(
            Interview.status == InterviewStatus.ACCEPTED, Interview.end_at + grace <= now, ~exists(overdue_event)
        )).all()
    marked = []
    for interview_id in candidate_ids:
        try:
            with SessionLocal() as db:
                interview = db.scalar(select(Interview).where(Interview.id == interview_id)
                                      .with_for_update(skip_locked=True))
                if interview is None:
                    continue  # the recruiter is changing it right now
                # Re-check on the locked row: never mark an interview whose outcome was just recorded
                if (interview.status != InterviewStatus.ACCEPTED or interview.outcome_at is not None
                        or interview.end_at + grace > now):
                    db.rollback()
                    continue
                inserted = db.scalar(insert(InterviewEvent).values(
                    interview_id=interview.id, event_type="outcome_overdue", actor=EventActor.SYSTEM,
                    from_status=interview.status, to_status=interview.status, details={},
                ).on_conflict_do_nothing(index_elements=["interview_id", "event_type"],
                                         index_where=text("event_type IN ('expired', 'outcome_overdue')"))
                 .returning(InterviewEvent.id)) is not None
                if inserted:
                    application = db.get(Application, interview.application_id)
                    job = db.get(Job, application.job_id)
                    notification_service.notify_recruiter(
                        db, "outcome_overdue", "Interview outcome needed",
                        f"Please record the outcome of the {job.title} interview on {_when(interview.start_at)}.",
                        f"interview:{interview.id}:outcome_overdue", "/recruiter/interviews",
                    )
                    marked.append(interview.id)
                db.commit()
        except Exception:
            logger.exception("Overdue check for interview %s failed", interview_id)
    return marked


def missed_interviews_needing_resync(now: datetime | None = None) -> list[tuple[int, int]]:
    """9.10: latest missed interviews still without an Agent 3 note. Returns (application_id, interview_id)."""
    now = now or now_utc()
    cutoff = now - timedelta(minutes=settings.MISSED_RESYNC_DELAY_MINUTES)
    with SessionLocal() as db:
        newest = select(func.max(Interview.id)).group_by(Interview.application_id)
        rows = db.execute(select(Interview.application_id, Interview.id).where(
            Interview.status.in_(MISSED_INTERVIEW_STATUSES),
            Interview.ai_tracking_note.is_(None),
            Interview.updated_at <= cutoff,
            Interview.id.in_(newest),
        )).all()
    return [(a, i) for a, i in rows]


def save_tracking_note(interview_id: int, note: dict) -> bool:
    """Write the Agent 3 note only while it is still empty (first saved answer wins)."""
    with SessionLocal() as db:
        result = db.execute(update(Interview).where(Interview.id == interview_id,
                                                    Interview.ai_tracking_note.is_(None))
                            .values(ai_tracking_note=note))
        db.commit()
        return result.rowcount == 1


def tracking_context(db: Session, interview: Interview, application: Application) -> dict:
    """The facts Agent 3 receives (no personal data beyond what is needed)."""
    history = db.scalars(select(Interview).where(Interview.application_id == application.id)
                         .order_by(Interview.id)).all()
    job = db.get(Job, application.job_id)
    return {
        "job_title": job.title,
        "status": interview.status,
        "attempt_type": interview.attempt_type,
        "scheduled_start": interview.start_at.isoformat(),
        "invited_at": interview.invited_at.isoformat(),
        "responded_at": interview.responded_at.isoformat() if interview.responded_at else None,
        "follow_ups_used": application.follow_up_count,
        "previous_interviews": [{"attempt_type": i.attempt_type, "status": i.status}
                                for i in history if i.id != interview.id],
    }
