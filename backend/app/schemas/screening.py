from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel


class ScreeningResultSummary(BaseModel):
    id: int
    run_number: int
    status: str
    category: str | None
    priority: str | None
    confidence: str | None
    created_at: datetime


class ScreeningResultOut(ORMModel):
    id: int
    application_id: int
    run_number: int
    status: str
    job_snapshot: dict
    report: dict | None
    error_message: str | None
    category: str | None
    priority: str | None
    recommendation: dict | None
    recommendation_error: str | None
    model_name: str
    prompt_version: str
    created_at: datetime
    recommended_at: datetime | None


class RescreenOut(BaseModel):
    application_id: int
    status: str
    requested_run: int
