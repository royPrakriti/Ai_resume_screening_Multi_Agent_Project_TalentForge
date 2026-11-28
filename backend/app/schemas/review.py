from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import ReviewDecision
from app.schemas.common import ORMModel
from app.schemas.interview import SlotSuggestionsOut


class ReviewCreate(BaseModel):
    decision: ReviewDecision
    note: str | None = Field(default=None, max_length=5000)


class ReviewActionOut(ORMModel):
    id: int
    decision: str
    note: str | None
    screening_result_id: int | None
    created_at: datetime


class ReviewResult(BaseModel):
    review: ReviewActionOut
    application_status: str
    slot_suggestions: SlotSuggestionsOut | None = None
