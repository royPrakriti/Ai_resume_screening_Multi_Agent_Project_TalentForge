from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import InterviewOutcome, InterviewResponse
from app.schemas.common import IdName, JobRef


class InterviewCreate(BaseModel):
    slot_id: int
    meeting_details: str = Field(min_length=2, max_length=1000)


class FollowUpCreate(InterviewCreate):
    pass


class RespondRequest(BaseModel):
    response: InterviewResponse


class OutcomeRequest(BaseModel):
    outcome: InterviewOutcome
    notes: str | None = Field(default=None, max_length=5000)


class ReasonRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=1000)


class OptionalReasonRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class InterviewEventOut(BaseModel):
    id: int
    event_type: str
    actor: str
    from_status: str | None
    to_status: str | None
    details: dict | None
    created_at: datetime


class InterviewOut(BaseModel):
    id: int
    application_id: int
    candidate: IdName
    job: JobRef
    attempt_type: str
    previous_interview_id: int | None
    status: str
    start_at: datetime
    end_at: datetime
    meeting_details: str
    invited_at: datetime
    responded_at: datetime | None
    outcome_at: datetime | None
    cancelled_at: datetime | None
    follow_up_eligible: bool
    outcome_overdue: bool


class InterviewDetail(InterviewOut):
    cancel_reason: str | None
    outcome_notes: str | None
    ai_tracking_note: dict | None
    events: list[InterviewEventOut]


class InterviewCandidateView(BaseModel):
    id: int
    job: JobRef
    attempt_type: str
    status: str
    start_at: datetime
    end_at: datetime
    meeting_details: str
    invited_at: datetime
    responded_at: datetime | None
    can_respond: bool


class SlotSuggestion(BaseModel):
    slot_id: int
    start_at: datetime
    end_at: datetime
    rank: int
    reason: str


class TrackingRecommendation(BaseModel):
    recommended_action: str
    reason: str


class SlotSuggestionsOut(BaseModel):
    application_id: int
    purpose: str | None
    source: str
    generated_at: datetime | None
    suggestions: list[SlotSuggestion]
    tracking_recommendation: TrackingRecommendation | None = None
    message: str | None = None
