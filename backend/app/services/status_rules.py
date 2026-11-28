"""Allowed status transitions (CONTRACTS.md section 4).

Every status change in the code goes through these checks, so an illegal change is impossible.
"""

from app.exceptions import invalid_transition
from app.models.enums import ApplicationStatus as A
from app.models.enums import CandidateStage
from app.models.enums import InterviewStatus as I

APPLICATION_TRANSITIONS: dict[str, set[str]] = {
    A.SUBMITTED: {A.SCREENING},
    A.RESCREEN_REQUESTED: {A.SCREENING},
    # screening -> submitted / rescreen_requested is the worker's retry; -> rescreen_requested is also the recruiter's manual retry
    A.SCREENING: {A.AWAITING_REVIEW, A.SUBMITTED, A.RESCREEN_REQUESTED},
    A.AWAITING_REVIEW: {A.RESCREEN_REQUESTED, A.ON_HOLD, A.NOT_PROCEEDING, A.INTERVIEWING},
    A.ON_HOLD: {A.RESCREEN_REQUESTED, A.NOT_PROCEEDING, A.INTERVIEWING},
    A.INTERVIEWING: {A.COMPLETED, A.CLOSED},
    A.NOT_PROCEEDING: set(),
    A.COMPLETED: set(),
    A.CLOSED: set(),
}

INTERVIEW_TRANSITIONS: dict[str, set[str]] = {
    I.INVITED: {I.ACCEPTED, I.DECLINED, I.EXPIRED, I.CANCELLED, I.RESCHEDULED},
    I.ACCEPTED: {I.COMPLETED, I.NO_SHOW, I.CANCELLED, I.RESCHEDULED},
    I.DECLINED: set(),
    I.EXPIRED: set(),
    I.COMPLETED: set(),
    I.NO_SHOW: set(),
    I.CANCELLED: set(),
    I.RESCHEDULED: set(),
}

CANDIDATE_STAGE: dict[str, str] = {
    A.SUBMITTED: CandidateStage.UNDER_REVIEW,
    A.SCREENING: CandidateStage.UNDER_REVIEW,
    A.RESCREEN_REQUESTED: CandidateStage.UNDER_REVIEW,
    A.AWAITING_REVIEW: CandidateStage.UNDER_REVIEW,
    A.ON_HOLD: CandidateStage.UNDER_REVIEW,
    A.INTERVIEWING: CandidateStage.INTERVIEW_STAGE,
    A.COMPLETED: CandidateStage.INTERVIEW_COMPLETED,
    A.NOT_PROCEEDING: CandidateStage.NOT_SELECTED,
    A.CLOSED: CandidateStage.CLOSED,
}


def can_change_application(current: str, new: str) -> bool:
    return new in APPLICATION_TRANSITIONS.get(current, set())


def change_application_status(application, new: str) -> None:
    """Change an application's status, or raise INVALID_STATUS_TRANSITION."""
    if not can_change_application(application.status, new):
        raise invalid_transition(
            f"Application cannot move from '{application.status}' to '{new}'.",
            {"current_status": application.status, "requested_status": new},
        )
    application.status = new


def change_interview_status(interview, new: str) -> str:
    """Change an interview's status and return the old one, or raise INVALID_STATUS_TRANSITION."""
    if new not in INTERVIEW_TRANSITIONS.get(interview.status, set()):
        raise invalid_transition(
            f"Interview cannot move from '{interview.status}' to '{new}'.",
            {"current_status": interview.status, "requested_status": new},
        )
    old = interview.status
    interview.status = new
    return old


def candidate_stage(status: str) -> str:
    return CANDIDATE_STAGE[status]
