"""The 7 workflow nodes and the routing functions (CONTRACTS.md section 6).

Golden rules:
- Routing reads the DATABASE (the source of truth), not resume values.
- Interrupt nodes contain only interrupt() and a state update: LangGraph re-runs a paused node from its
  first line when it is resumed, so they must not write to the database.
- AI calls happen with no database session open, so connections are not held for a minute.
"""

import logging
from datetime import datetime, timezone

from langgraph.graph import END
from langgraph.types import interrupt
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.ai import client
from app.ai.grounding import find_tier1_employers
from app.ai.agents import candidate_intelligence_agent, interview_tracking_agent, resume_screening_agent
from app.ai.workflow.state import WorkflowState
from app.database import SessionLocal
from app.models import Application, Job, Resume, ScreeningResult
from app.models.enums import (
    ACTIVE_INTERVIEW_STATUSES,
    MISSED_INTERVIEW_STATUSES,
    ApplicationStatus,
    InterviewStatus,
)
from app.services import availability_service, interview_service

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ============================================ 1. screen_resume ============================================

def screen_resume(state: WorkflowState) -> dict:
    """Agent 1. Reuses an existing run for the requested run number, so no duplicate runs are saved."""
    application_id = state["application_id"]
    with SessionLocal() as db:
        application = db.get(Application, application_id)
        run_number = application.requested_screening_run
        existing = db.scalar(select(ScreeningResult.id).where(ScreeningResult.application_id == application_id,
                                                              ScreeningResult.run_number == run_number))
        if existing:
            return {"screening_result_id": existing}
        resume_text = db.scalar(select(Resume.extracted_text).where(Resume.application_id == application_id))
        job = db.get(Job, application.job_id)
        job_snapshot = {
            "job_id": job.id, "title": job.title, "description": job.description, "location": job.location,
            "employment_type": job.employment_type, "experience_level": job.experience_level,
            "requirements": job.requirements,
        }

    result = resume_screening_agent.screen_resume(resume_text, job_snapshot)  # never raises

    with SessionLocal() as db:
        new_id = db.scalar(
            insert(ScreeningResult).values(
                application_id=application_id, run_number=run_number, status=result["status"],
                job_snapshot=job_snapshot, report=result["report"], error_message=result["error"],
                model_name=client.model_name(), prompt_version=resume_screening_agent.PROMPT_VERSION,
            ).on_conflict_do_nothing(index_elements=["application_id", "run_number"]).returning(ScreeningResult.id)
        )
        db.commit()
        if new_id is None:  # another attempt saved this run first: use that one
            new_id = db.scalar(select(ScreeningResult.id).where(ScreeningResult.application_id == application_id,
                                                                ScreeningResult.run_number == run_number))
    return {"screening_result_id": new_id}


# ========================================= 2. recommend_candidate =========================================

def recommend_candidate(state: WorkflowState) -> dict:
    """Agent 2A. Skipped if the run failed or already has a recommendation. Does not change status."""
    with SessionLocal() as db:
        run = db.get(ScreeningResult, state["screening_result_id"])
        if run.status != "succeeded" or run.recommendation is not None or run.recommendation_error is not None:
            return {}
        report, job_snapshot = run.report, run.job_snapshot
        resume_text = db.scalar(select(Resume.extracted_text).where(Resume.application_id == state["application_id"]))

    result = candidate_intelligence_agent.recommend(report, job_snapshot)  # never raises
    recommendation = result["recommendation"]
    values = {"recommended_at": _now()}
    if recommendation:
        # Deterministic, informational: only used to order candidates with the SAME priority
        recommendation["tier1_employers"] = find_tier1_employers(resume_text or "", report)
        values |= {"recommendation": recommendation, "category": recommendation["category"],
                   "priority": recommendation["priority"]}
    else:
        values |= {"recommendation_error": result["error"]}

    with SessionLocal() as db:
        db.execute(update(ScreeningResult).where(
            ScreeningResult.id == state["screening_result_id"],
            ScreeningResult.recommendation.is_(None), ScreeningResult.recommendation_error.is_(None),
        ).values(**values))
        db.commit()
    return {}


# ========================================== 3. recruiter_review ⏸ ==========================================

def recruiter_review(state: WorkflowState) -> dict:
    interrupt({"type": "review", "screening_result_id": state.get("screening_result_id")})
    return {}


def route_after_review(state: WorkflowState) -> str:
    with SessionLocal() as db:
        status = db.scalar(select(Application.status).where(Application.id == state["application_id"]))
    if status == ApplicationStatus.SCREENING:
        return "screen_resume"          # re-screen claimed by the worker
    if status == ApplicationStatus.INTERVIEWING:
        return "suggest_slots"
    if status == ApplicationStatus.NOT_PROCEEDING:
        return END
    return "recruiter_review"           # e.g. on_hold: pause again


# =========================================== 4. suggest_slots ===========================================

def suggest_slots(state: WorkflowState) -> dict:
    """Agent 2B on slots Python has already checked. Respects Agent 3's recommendation for follow-ups."""
    application_id = state["application_id"]
    with SessionLocal() as db:
        application = db.get(Application, application_id)
        job_title = db.scalar(select(Job.title).where(Job.id == application.job_id))
        latest = interview_service.latest_interview(db, application_id)
        if latest is None:
            purpose = "initial"
        elif latest.status == InterviewStatus.RESCHEDULED:
            purpose = "reschedule"
        elif latest.status in MISSED_INTERVIEW_STATUSES:
            purpose = "follow_up"
        else:
            purpose = "initial"
        note = latest.ai_tracking_note if (latest and purpose == "follow_up") else None
        free = availability_service.free_slots(db, _now())

    tracking = ({"recommended_action": note["recommended_action"], "reason": note["reason"]} if note else None)
    base = {"purpose": purpose, "generated_at": _now().isoformat(), "tracking_recommendation": tracking}

    if purpose == "follow_up" and note and note["recommended_action"] == "close_application" \
            and not state.get("slots_requested"):
        payload = {**base, "source": "none", "suggestions": [],
                   "message": "Agent 3 recommends closing this application. Close it, or use refresh "
                              "to get follow-up slot suggestions anyway."}
    elif not free:
        payload = {**base, "source": "none", "suggestions": [],
                   "message": "No free slots. Add availability, then refresh."}
    else:
        result = candidate_intelligence_agent.suggest_slots(free, {"purpose": purpose, "job_title": job_title,
                                                                  "now_utc": _now().isoformat()})
        payload = {**base, "source": result["source"], "suggestions": result["suggestions"], "message": None}

    return {"slot_payload": payload, "slot_purpose": purpose, "slots_requested": False}


# ============================================ 5. confirm_slot ⏸ ============================================

def confirm_slot(state: WorkflowState) -> dict:
    value = interrupt(state.get("slot_payload") or {})
    return {"slots_requested": isinstance(value, dict) and value.get("action") == "refresh"}


# =========================================== 6. wait_for_event ⏸ ===========================================

def wait_for_event(state: WorkflowState) -> dict:
    value = interrupt({"type": "interview_event", "interview_id": state.get("current_interview_id")})
    return {"slots_requested": isinstance(value, dict) and value.get("action") == "refresh"}


# =========================================== 7. track_interview ===========================================

def track_interview(state: WorkflowState) -> dict:
    """Agent 3 for missed interviews that have no note yet. Status changes are NOT made here."""
    application_id = state["application_id"]
    with SessionLocal() as db:
        application = db.get(Application, application_id)
        latest = interview_service.latest_interview(db, application_id)
        if latest is None:
            return {"current_interview_id": None}
        needs_note = latest.status in MISSED_INTERVIEW_STATUSES and latest.ai_tracking_note is None
        if needs_note:
            eligible = interview_service.follow_up_eligible(db, latest, application)
            context = interview_service.tracking_context(db, latest, application)
        latest_id = latest.id

    if needs_note:
        note = interview_tracking_agent.assess_missed_interview(context, eligible)  # never raises
        interview_service.save_tracking_note(latest_id, note)
    return {"current_interview_id": latest_id}


def route_after_tracking(state: WorkflowState) -> str:
    with SessionLocal() as db:
        application = db.get(Application, state["application_id"])
        if application.status in (ApplicationStatus.COMPLETED, ApplicationStatus.CLOSED,
                                  ApplicationStatus.NOT_PROCEEDING):
            return END
        latest = interview_service.latest_interview(db, application.id)
        if latest is None:
            return "suggest_slots"
        if latest.status in ACTIVE_INTERVIEW_STATUSES:
            return "wait_for_event"
        if latest.status == InterviewStatus.RESCHEDULED:
            return "suggest_slots"
        if latest.status in MISSED_INTERVIEW_STATUSES and interview_service.follow_up_eligible(db, latest, application):
            return "suggest_slots"   # suggest_slots respects Agent 3's recommendation
    logger.warning("Application %s: unexpected state after tracking; pausing safely", state["application_id"])
    return "wait_for_event"
