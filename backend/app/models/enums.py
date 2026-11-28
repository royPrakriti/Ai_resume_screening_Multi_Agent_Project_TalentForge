"""All enum values from CONTRACTS.md section 2.

Stored in the database as plain VARCHAR text (not native PostgreSQL enum types).
StrEnum members compare equal to their text value, e.g. ApplicationStatus.SCREENING == "screening".
"""

from enum import StrEnum


class UserRole(StrEnum):
    CANDIDATE = "candidate"
    RECRUITER = "recruiter"


class JobStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class EmploymentType(StrEnum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    INTERNSHIP = "internship"


class ExperienceLevel(StrEnum):
    ENTRY = "entry"
    MID = "mid"
    SENIOR = "senior"


class ApplicationStatus(StrEnum):
    SUBMITTED = "submitted"
    SCREENING = "screening"
    RESCREEN_REQUESTED = "rescreen_requested"
    AWAITING_REVIEW = "awaiting_review"
    ON_HOLD = "on_hold"
    NOT_PROCEEDING = "not_proceeding"
    INTERVIEWING = "interviewing"
    COMPLETED = "completed"
    CLOSED = "closed"


class CandidateStage(StrEnum):
    UNDER_REVIEW = "under_review"
    INTERVIEW_STAGE = "interview_stage"
    INTERVIEW_COMPLETED = "interview_completed"
    NOT_SELECTED = "not_selected"
    CLOSED = "closed"


class ScreeningStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class RecommendationCategory(StrEnum):
    STRONG_DIRECT_MATCH = "strong_direct_match"
    STRONG_POTENTIAL = "strong_potential"
    LOW_OR_INSUFFICIENT_EVIDENCE = "low_or_insufficient_evidence"


class ReviewPriority(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ReviewDecision(StrEnum):
    PROCEED = "proceed"
    HOLD = "hold"
    DO_NOT_PROCEED = "do_not_proceed"


class RequirementStatus(StrEnum):
    MET = "met"
    PARTIALLY_MET = "partially_met"
    NOT_MET = "not_met"
    UNCLEAR = "unclear"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class DimensionRating(StrEnum):
    STRONG = "strong"
    MODERATE = "moderate"
    LIMITED = "limited"
    UNCLEAR = "unclear"


class InterviewAttemptType(StrEnum):
    INITIAL = "initial"
    RESCHEDULE = "reschedule"
    FOLLOW_UP = "follow_up"


class InterviewStatus(StrEnum):
    INVITED = "invited"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    EXPIRED = "expired"
    COMPLETED = "completed"
    NO_SHOW = "no_show"
    CANCELLED = "cancelled"
    RESCHEDULED = "rescheduled"


class InterviewResponse(StrEnum):
    ACCEPT = "accept"
    DECLINE = "decline"


class InterviewOutcome(StrEnum):
    COMPLETED = "completed"
    NO_SHOW = "no_show"


class EventActor(StrEnum):
    CANDIDATE = "candidate"
    RECRUITER = "recruiter"
    SYSTEM = "system"


class TrackingAction(StrEnum):
    OFFER_FOLLOW_UP = "offer_follow_up"
    CLOSE_APPLICATION = "close_application"


# Helpful groups used across services
ACTIVE_INTERVIEW_STATUSES = (InterviewStatus.INVITED, InterviewStatus.ACCEPTED)
MISSED_INTERVIEW_STATUSES = (InterviewStatus.EXPIRED, InterviewStatus.NO_SHOW)
SCREENING_QUEUE_STATUSES = (ApplicationStatus.SUBMITTED, ApplicationStatus.RESCREEN_REQUESTED)
