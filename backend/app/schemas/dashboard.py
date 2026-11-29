from pydantic import BaseModel


class JobCounts(BaseModel):
    open: int
    closed: int


class ApplicationCounts(BaseModel):
    total: int
    by_status: dict[str, int]
    by_category: dict[str, int]
    by_priority: dict[str, int]
    screening_queued: int
    screening_in_progress: int
    screening_failed: int
    screening_stalled: int


class InterviewCounts(BaseModel):
    upcoming_7_days: int
    pending_responses: int
    missed_awaiting_action: int
    outcome_overdue: int


class RecruiterDashboardOut(BaseModel):
    jobs: JobCounts
    applications: ApplicationCounts
    interviews: InterviewCounts
