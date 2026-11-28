from app.ai import client as ai_client
from app.ai.agents import candidate_intelligence_agent, resume_screening_agent
from app.ai.grounding import check_recommendation
from conftest import apply, auth, create_job, screen_all


def test_direct_match_not_allowed_with_unmet_essential():
    report = {"requirement_findings": [{"requirement_id": "R1", "is_essential": True, "status": "not_met"}]}
    result = check_recommendation({"category": "strong_direct_match"}, report)
    assert result["category"] == "strong_potential"
    assert "R1" in result["consistency_adjustments"][0]


def test_ai_failure_becomes_failed_run_not_crash(monkeypatch):
    def broken(*args, **kwargs):
        raise ai_client.AIError("AI service error: Timeout")

    monkeypatch.setattr(ai_client, "is_fake", lambda: False)
    monkeypatch.setattr(ai_client, "invoke_structured", broken)
    snapshot = {"title": "t", "description": "d", "requirements": [{"id": "R1", "text": "x", "is_essential": True}]}
    screening = resume_screening_agent.screen_resume("some resume text", snapshot)
    assert screening["status"] == "failed" and "Timeout" in screening["error"]
    recommendation = candidate_intelligence_agent.recommend({"coverage": {}}, snapshot)
    assert recommendation["recommendation"] is None and recommendation["error"]


def test_slot_suggestions_only_use_real_slots(monkeypatch):
    from app.ai.structured_outputs import SlotPick, SlotSuggestionResult

    monkeypatch.setattr(ai_client, "is_fake", lambda: False)
    monkeypatch.setattr(ai_client, "invoke_structured", lambda *a, **k: SlotSuggestionResult(suggestions=[
        SlotPick(slot_id=999, rank=1, reason="invented"), SlotPick(slot_id=2, rank=2, reason="real")]))
    free = [{"slot_id": 1, "start_at": "2030-01-01T10:00:00+00:00", "end_at": "2030-01-01T11:00:00+00:00"},
            {"slot_id": 2, "start_at": "2030-01-02T10:00:00+00:00", "end_at": "2030-01-02T11:00:00+00:00"}]
    result = candidate_intelligence_agent.suggest_slots(free, {})
    assert result["source"] == "ai"
    assert [s["slot_id"] for s in result["suggestions"]] == [2]


def test_slot_fallback_when_ai_fails(monkeypatch):
    monkeypatch.setattr(ai_client, "is_fake", lambda: False)
    monkeypatch.setattr(ai_client, "invoke_structured", lambda *a, **k: (_ for _ in ()).throw(ai_client.AIError("x")))
    free = [{"slot_id": i, "start_at": f"2030-01-0{i}T10:00:00+00:00", "end_at": "x"} for i in (3, 1, 2, 4)]
    result = candidate_intelligence_agent.suggest_slots(free, {})
    assert result["source"] == "fallback"
    assert [s["slot_id"] for s in result["suggestions"]] == [1, 2, 3]


def test_low_evidence_candidates_are_never_rejected(client, recruiter_token, candidate_token):
    job = create_job(client, recruiter_token)
    application_id = apply(client, candidate_token, job["id"], content=None).json()["id"]
    screen_all()
    detail = client.get(f"/api/applications/{application_id}", headers=auth(recruiter_token)).json()
    # whatever the AI says, the application waits for a human decision
    assert detail["status"] == "awaiting_review"
    assert detail["latest_screening"]["recommendation"]["category"] in (
        "strong_direct_match", "strong_potential", "low_or_insufficient_evidence")
