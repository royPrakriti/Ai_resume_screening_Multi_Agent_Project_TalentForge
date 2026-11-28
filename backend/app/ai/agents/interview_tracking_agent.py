"""Agent 3: Interview Tracking and Follow-up.

Interprets a MISSED interview and advises the recruiter. Python decides eligibility; the AI only advises.
Never raises: on any AI problem it returns a fallback note (source = "fallback").
"""

import logging

from app.ai import client
from app.ai.prompts import tracking_prompt
from app.ai.structured_outputs import TrackingAssessment
from app.config import settings

logger = logging.getLogger(__name__)


def assess_missed_interview(context: dict, follow_up_eligible: bool) -> dict:
    """Return a TrackingNote dict (CONTRACTS.md section 5.4)."""
    context = {**context, "follow_up_eligible": follow_up_eligible}
    if not client.is_fake():
        try:
            result = client.invoke_structured(
                TrackingAssessment,
                tracking_prompt.SYSTEM_PROMPT,
                tracking_prompt.build_user_prompt(context),
                timeout=settings.AI_SHORT_TIMEOUT_SECONDS,
            )
            note = {**result.model_dump(), "follow_up_eligible": follow_up_eligible, "source": "ai"}
            if not follow_up_eligible and note["recommended_action"] == "offer_follow_up":
                # Python is the authority on eligibility
                note["recommended_action"] = "close_application"
                note["reason"] += " [Changed to close_application: a follow-up is not allowed.]"
                note["draft_message_to_candidate"] = None
            return note
        except Exception as exc:
            logger.warning("Tracking AI failed, using fallback note: %s", exc)
    return _fallback_note(context, follow_up_eligible)


def _fallback_note(context: dict, follow_up_eligible: bool) -> dict:
    what = ("did not respond to the invitation before it started" if context.get("status") == "expired"
            else "accepted the invitation but did not attend")
    if follow_up_eligible:
        action, reason = "offer_follow_up", "The one allowed follow-up has not been used yet."
        message = ("We noticed you were unable to attend your scheduled interview. "
                   "We would like to offer you one more interview time.")
    else:
        action, reason = "close_application", "The one allowed follow-up has already been used or is not allowed."
        message = None
    return {
        "situation_summary": f"The candidate {what}.",
        "recommended_action": action,
        "reason": reason,
        "draft_message_to_candidate": message,
        "follow_up_eligible": follow_up_eligible,
        "source": "fallback",
    }
