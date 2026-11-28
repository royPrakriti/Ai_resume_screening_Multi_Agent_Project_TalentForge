from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.dependencies import get_db, require_candidate, require_recruiter
from app.models import User
from app.models.enums import InterviewStatus
from app.schemas.application import ApplicationDetail
from app.schemas.common import Page
from app.schemas.interview import (
    FollowUpCreate,
    InterviewCandidateView,
    InterviewCreate,
    InterviewDetail,
    InterviewOut,
    OptionalReasonRequest,
    OutcomeRequest,
    ReasonRequest,
    RespondRequest,
    SlotSuggestionsOut,
)
from app.services import application_service, interview_service

router = APIRouter(tags=["Interviews"])


# ------------------------------ scheduling (recruiter) ------------------------------

@router.get("/applications/{application_id}/slot-suggestions", response_model=SlotSuggestionsOut)
def slot_suggestions(application_id: int, _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    return interview_service.get_slot_suggestions(db, application_id)


@router.post("/applications/{application_id}/slot-suggestions/refresh", response_model=SlotSuggestionsOut)
def refresh_slot_suggestions(application_id: int, _: User = Depends(require_recruiter),
                             db: Session = Depends(get_db)):
    return interview_service.refresh_slot_suggestions(db, application_id)


@router.post("/applications/{application_id}/interviews", response_model=InterviewOut,
             status_code=status.HTTP_201_CREATED)
def confirm_slot(application_id: int, data: InterviewCreate, _: User = Depends(require_recruiter),
                 db: Session = Depends(get_db)):
    """Recruiter confirms a slot: creates the interview and notifies the candidate."""
    return interview_service.create_interview(db, application_id, data)


@router.post("/applications/{application_id}/close", response_model=ApplicationDetail)
def close_application(application_id: int, data: OptionalReasonRequest, _: User = Depends(require_recruiter),
                      db: Session = Depends(get_db)):
    interview_service.close_application(db, application_id, data.reason)
    return application_service.get_detail(db, application_id)


# ------------------------------ interviews (recruiter) ------------------------------

@router.get("/interviews", response_model=Page[InterviewOut])
def list_interviews(status_filter: InterviewStatus | None = Query(None, alias="status"), pending: bool | None = None,
                    missed: bool | None = None, start: datetime | None = Query(None, alias="from"),
                    end: datetime | None = Query(None, alias="to"), application_id: int | None = None,
                    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                    _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    items, total = interview_service.list_interviews(db, status_filter, pending, missed, start, end,
                                                     application_id, page, page_size)
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/interviews/mine", response_model=list[InterviewCandidateView])
def my_interviews(pending: bool | None = None, user: User = Depends(require_candidate),
                  db: Session = Depends(get_db)):
    return interview_service.list_my_interviews(db, user, pending)


@router.get("/interviews/{interview_id}", response_model=InterviewDetail)
def interview_detail(interview_id: int, _: User = Depends(require_recruiter), db: Session = Depends(get_db)):
    return interview_service.interview_detail(db, interview_id)


@router.post("/interviews/{interview_id}/outcome", response_model=InterviewDetail)
def record_outcome(interview_id: int, data: OutcomeRequest, _: User = Depends(require_recruiter),
                   db: Session = Depends(get_db)):
    return interview_service.record_outcome(db, interview_id, data.outcome, data.notes)


@router.post("/interviews/{interview_id}/cancel", response_model=InterviewDetail)
def cancel(interview_id: int, data: ReasonRequest, _: User = Depends(require_recruiter),
           db: Session = Depends(get_db)):
    return interview_service.cancel_interview(db, interview_id, data.reason)


@router.post("/interviews/{interview_id}/reschedule", response_model=SlotSuggestionsOut)
def reschedule(interview_id: int, data: ReasonRequest, _: User = Depends(require_recruiter),
               db: Session = Depends(get_db)):
    return interview_service.reschedule_interview(db, interview_id, data.reason)


@router.post("/interviews/{interview_id}/follow-up", response_model=InterviewOut,
             status_code=status.HTTP_201_CREATED)
def follow_up(interview_id: int, data: FollowUpCreate, _: User = Depends(require_recruiter),
              db: Session = Depends(get_db)):
    """The one allowed follow-up after a missed interview (enforced by Python and the database)."""
    return interview_service.create_follow_up(db, interview_id, data)


# ------------------------------ candidate ------------------------------

@router.post("/interviews/{interview_id}/respond", response_model=InterviewCandidateView)
def respond(interview_id: int, data: RespondRequest, user: User = Depends(require_candidate),
            db: Session = Depends(get_db)):
    return interview_service.respond(db, user, interview_id, data.response)
