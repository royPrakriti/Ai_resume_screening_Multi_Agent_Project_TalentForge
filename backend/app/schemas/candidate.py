from datetime import datetime

from pydantic import BaseModel, Field


class CandidateProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    location: str | None = Field(default=None, max_length=150)
    headline: str | None = Field(default=None, max_length=200)
    years_experience: int | None = Field(default=None, ge=0, le=60)
    summary: str | None = Field(default=None, max_length=5000)
    linkedin_url: str | None = Field(default=None, max_length=300)


class CandidateProfileOut(BaseModel):
    user_id: int
    email: str
    full_name: str
    phone: str | None
    location: str | None
    headline: str | None
    years_experience: int | None
    summary: str | None
    linkedin_url: str | None
    updated_at: datetime | None
