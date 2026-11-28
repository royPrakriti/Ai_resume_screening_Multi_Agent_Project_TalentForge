from datetime import datetime

from pydantic import BaseModel, field_validator


class AvailabilityCreate(BaseModel):
    start_at: datetime
    end_at: datetime

    @field_validator("start_at", "end_at")
    @classmethod
    def must_have_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Include a timezone, e.g. 2026-12-03T05:30:00Z")
        return value


class AvailabilityOut(BaseModel):
    id: int
    start_at: datetime
    end_at: datetime
    is_active: bool
    is_booked: bool
    booked_interview_id: int | None
    created_at: datetime
