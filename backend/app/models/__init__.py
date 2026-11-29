"""Import every model here so Base.metadata knows all tables before create_all() runs."""

from app.models.application import Application
from app.models.candidate import CandidateProfile
from app.models.interview import Interview
from app.models.interview_event import InterviewEvent
from app.models.interviewer_availability import InterviewerAvailability
from app.models.job import Job
from app.models.notification import Notification
from app.models.resume import Resume
from app.models.review_action import ReviewAction
from app.models.screening_result import ScreeningResult
from app.models.user import User

__all__ = [
    "Application",
    "CandidateProfile",
    "Interview",
    "InterviewEvent",
    "InterviewerAvailability",
    "Job",
    "Notification",
    "Resume",
    "ReviewAction",
    "ScreeningResult",
    "User",
]
