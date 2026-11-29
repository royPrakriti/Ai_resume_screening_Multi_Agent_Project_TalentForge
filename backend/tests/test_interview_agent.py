from app.ai import client as ai_client
from app.ai.agents import interview_tracking_agent
from app.ai.structured_outputs import TrackingAssessment

CONTEXT = {"status": "no_show", "attempt_type": "initial", "job_title": "Dev"}


def test_fallback_note_follows_eligibility(monkeypatch):
    """When Azure fails, Agent 3 still returns a safe note based on Python's eligibility."""
    def azure_down(*args, **kwargs):
        raise ai_client.AIError("AI service error: APIConnectionError")

    monkeypatch.setattr(ai_client, "invoke_structured", azure_down)
    eligible = interview_tracking_agent.assess_missed_interview(CONTEXT, follow_up_eligible=True)
    assert eligible["recommended_action"] == "offer_follow_up" and eligible["source"] == "fallback"
    not_eligible = interview_tracking_agent.assess_missed_interview(CONTEXT, follow_up_eligible=False)
    assert not_eligible["recommended_action"] == "close_application"
    assert not_eligible["draft_message_to_candidate"] is None


def test_python_overrides_ai_when_follow_up_not_allowed(monkeypatch):
    monkeypatch.setattr(ai_client, "invoke_structured", lambda *a, **k: TrackingAssessment(
        situation_summary="Missed", recommended_action="offer_follow_up", reason="Seems keen",
        draft_message_to_candidate="Hi"))
    note = interview_tracking_agent.assess_missed_interview(CONTEXT, follow_up_eligible=False)
    assert note["recommended_action"] == "close_application"
    assert note["follow_up_eligible"] is False and note["source"] == "ai"


def test_ai_close_recommendation_kept_when_eligible(monkeypatch):
    monkeypatch.setattr(ai_client, "invoke_structured", lambda *a, **k: TrackingAssessment(
        situation_summary="Never answered", recommended_action="close_application", reason="No engagement",
        draft_message_to_candidate=None))
    note = interview_tracking_agent.assess_missed_interview(CONTEXT, follow_up_eligible=True)
    assert note["recommended_action"] == "close_application"
