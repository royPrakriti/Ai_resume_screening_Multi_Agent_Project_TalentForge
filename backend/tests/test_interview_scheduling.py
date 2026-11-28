"""Scheduling, responses, outcomes, missed interviews, one-time follow-up, overdue outcomes."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app import worker
from app.ai.workflow import workflow
from app.database import SessionLocal
from app.models import Interview, InterviewEvent, Notification
from app.services import interview_service
from conftest import add_slot, application_ready_for_interview, auth, move_interview_to_past, register


def _book(client, recruiter_token, application_id, hours=48):
    slot = add_slot(client, recruiter_token, hours)
    response = client.post(f"/api/applications/{application_id}/interviews",
                           json={"slot_id": slot["id"], "meeting_details": "https://teams.example/meet"},
                           headers=auth(recruiter_token))
    assert response.status_code == 201, response.text
    return response.json(), slot


def _events(interview_id, event_type):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).where(InterviewEvent.interview_id == interview_id,
                                                    InterviewEvent.event_type == event_type))


def test_book_and_no_double_booking(client, recruiter_token, candidate_token):
    application_id = application_ready_for_interview(client, recruiter_token, candidate_token)
    interview, slot = _book(client, recruiter_token, application_id)
    assert interview["status"] == "invited" and interview["attempt_type"] == "initial"
    assert workflow.pending_interrupt(application_id)[0] == "wait_for_event"
    notes = client.get("/api/notifications", headers=auth(candidate_token)).json()["items"]
    assert "interview_invited" in {n["type"] for n in notes}

    other = application_ready_for_interview(client, recruiter_token, register(client, "bob@test.com"))
    clash = client.post(f"/api/applications/{other}/interviews",
                        json={"slot_id": slot["id"], "meeting_details": "Teams"}, headers=auth(recruiter_token))
    assert clash.status_code == 409 and clash.json()["error"]["code"] == "SLOT_ALREADY_BOOKED"
    # the booked slot cannot be deleted
    assert client.delete(f"/api/availability/{slot['id']}", headers=auth(recruiter_token)).status_code == 409


def test_overlapping_and_past_slots_rejected(client, recruiter_token):
    add_slot(client, recruiter_token, 48, 60)
    start = datetime.now(timezone.utc) + timedelta(hours=48, minutes=30)
    overlap = client.post("/api/availability", headers=auth(recruiter_token), json={
        "start_at": start.isoformat(), "end_at": (start + timedelta(minutes=60)).isoformat()})
    assert overlap.json()["error"]["code"] == "SLOT_OVERLAP"
    past = datetime.now(timezone.utc) - timedelta(hours=1)
    response = client.post("/api/availability", headers=auth(recruiter_token), json={
        "start_at": past.isoformat(), "end_at": (past + timedelta(minutes=30)).isoformat()})
    assert response.json()["error"]["code"] == "SLOT_IN_PAST"


def test_accept_is_idempotent_and_decline_after_accept_blocked(client, recruiter_token, candidate_token):
    application_id = application_ready_for_interview(client, recruiter_token, candidate_token)
    interview, _ = _book(client, recruiter_token, application_id)
    url = f"/api/interviews/{interview['id']}/respond"
    assert client.post(url, json={"response": "accept"}, headers=auth(candidate_token)).json()["status"] == "accepted"
    assert client.post(url, json={"response": "accept"}, headers=auth(candidate_token)).status_code == 200
    assert _events(interview["id"], "accepted") == 1  # no duplicate event
    assert client.post(url, json={"response": "decline"}, headers=auth(candidate_token)).status_code == 409
    # another candidate cannot respond
    other = register(client, "eve@test.com")
    assert client.post(url, json={"response": "decline"}, headers=auth(other)).status_code == 404


def test_decline_closes_application_without_follow_up(client, recruiter_token, candidate_token):
    application_id = application_ready_for_interview(client, recruiter_token, candidate_token)
    interview, _ = _book(client, recruiter_token, application_id)
    client.post(f"/api/interviews/{interview['id']}/respond", json={"response": "decline"},
                headers=auth(candidate_token))
    detail = client.get(f"/api/applications/{application_id}", headers=auth(recruiter_token)).json()
    assert detail["status"] == "closed"
    follow = client.post(f"/api/interviews/{interview['id']}/follow-up",
                         json={"slot_id": add_slot(client, recruiter_token, 80)["id"], "meeting_details": "Teams"},
                         headers=auth(recruiter_token))
    assert follow.status_code == 409


def test_outcome_rules_and_completion(client, recruiter_token, candidate_token):
    application_id = application_ready_for_interview(client, recruiter_token, candidate_token)
    interview, _ = _book(client, recruiter_token, application_id)
    client.post(f"/api/interviews/{interview['id']}/respond", json={"response": "accept"},
                headers=auth(candidate_token))
    early = client.post(f"/api/interviews/{interview['id']}/outcome", json={"outcome": "completed"},
                        headers=auth(recruiter_token))
    assert early.json()["error"]["code"] == "INTERVIEW_NOT_STARTED"
    move_interview_to_past(interview["id"])
    done = client.post(f"/api/interviews/{interview['id']}/outcome", json={"outcome": "completed", "notes": "Strong"},
                       headers=auth(recruiter_token))
    assert done.json()["status"] == "completed"
    assert client.get(f"/api/applications/{application_id}", headers=auth(recruiter_token)).json()["status"] == "completed"
    assert workflow.get_state(application_id).next == ()


def test_expired_invitation_follow_up_once_then_completed(client, recruiter_token, candidate_token):
    application_id = application_ready_for_interview(client, recruiter_token, candidate_token)
    interview, _ = _book(client, recruiter_token, application_id)
    move_interview_to_past(interview["id"])

    worker.run_time_checks()
    worker.run_time_checks()  # running twice changes nothing
    detail = client.get(f"/api/interviews/{interview['id']}", headers=auth(recruiter_token)).json()
    assert detail["status"] == "expired" and detail["follow_up_eligible"] is True
    assert _events(interview["id"], "expired") == 1
    assert detail["ai_tracking_note"]["recommended_action"] == "offer_follow_up"  # Agent 3 (fallback in demo mode)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).where(Notification.type == "interview_missed")) == 1

    # Agent 3 recommended a follow-up, so suggestions are ready
    suggestions = client.get(f"/api/applications/{application_id}/slot-suggestions",
                             headers=auth(recruiter_token)).json()
    assert suggestions["purpose"] == "follow_up"

    slot = add_slot(client, recruiter_token, 100)
    follow = client.post(f"/api/interviews/{interview['id']}/follow-up",
                         json={"slot_id": slot["id"], "meeting_details": "Teams"}, headers=auth(recruiter_token))
    assert follow.status_code == 201 and follow.json()["attempt_type"] == "follow_up"
    second = client.post(f"/api/interviews/{interview['id']}/follow-up",
                         json={"slot_id": add_slot(client, recruiter_token, 120)["id"], "meeting_details": "Teams"},
                         headers=auth(recruiter_token))
    assert second.json()["error"]["code"] == "FOLLOW_UP_LIMIT_REACHED"

    follow_id = follow.json()["id"]
    client.post(f"/api/interviews/{follow_id}/respond", json={"response": "accept"}, headers=auth(candidate_token))
    move_interview_to_past(follow_id)
    client.post(f"/api/interviews/{follow_id}/outcome", json={"outcome": "completed"}, headers=auth(recruiter_token))

    pending = client.get("/api/interviews?pending=true", headers=auth(recruiter_token)).json()
    assert pending["total"] == 0                       # no longer pending
    history = client.get(f"/api/interviews?application_id={application_id}", headers=auth(recruiter_token)).json()
    assert {i["status"] for i in history["items"]} == {"expired", "completed"}  # history kept


def test_missed_follow_up_closes_application(client, recruiter_token, candidate_token):
    application_id = application_ready_for_interview(client, recruiter_token, candidate_token)
    interview, _ = _book(client, recruiter_token, application_id)
    move_interview_to_past(interview["id"])
    worker.run_time_checks()
    slot = add_slot(client, recruiter_token, 100)
    follow_id = client.post(f"/api/interviews/{interview['id']}/follow-up",
                            json={"slot_id": slot["id"], "meeting_details": "Teams"},
                            headers=auth(recruiter_token)).json()["id"]
    client.post(f"/api/interviews/{follow_id}/respond", json={"response": "accept"}, headers=auth(candidate_token))
    move_interview_to_past(follow_id)
    no_show = client.post(f"/api/interviews/{follow_id}/outcome", json={"outcome": "no_show"},
                          headers=auth(recruiter_token)).json()
    assert no_show["follow_up_eligible"] is False
    assert no_show["ai_tracking_note"]["recommended_action"] == "close_application"
    assert client.get(f"/api/applications/{application_id}", headers=auth(recruiter_token)).json()["status"] == "closed"


def test_agent3_close_recommendation_is_respected(client, recruiter_token, candidate_token, monkeypatch):
    from app.ai.agents import interview_tracking_agent

    monkeypatch.setattr(interview_tracking_agent, "assess_missed_interview", lambda ctx, eligible: {
        "situation_summary": "Never answered", "recommended_action": "close_application", "reason": "No contact",
        "draft_message_to_candidate": None, "follow_up_eligible": eligible, "source": "ai"})
    application_id = application_ready_for_interview(client, recruiter_token, candidate_token)
    interview, _ = _book(client, recruiter_token, application_id)
    add_slot(client, recruiter_token, 100)
    move_interview_to_past(interview["id"])
    worker.run_time_checks()

    shown = client.get(f"/api/applications/{application_id}/slot-suggestions", headers=auth(recruiter_token)).json()
    assert shown["suggestions"] == [] and shown["source"] == "none"
    assert shown["tracking_recommendation"]["recommended_action"] == "close_application"
    # nothing happened automatically: the application waits for the recruiter
    assert client.get(f"/api/applications/{application_id}", headers=auth(recruiter_token)).json()["status"] == "interviewing"
    # recruiter overrides with refresh
    refreshed = client.post(f"/api/applications/{application_id}/slot-suggestions/refresh",
                            headers=auth(recruiter_token)).json()
    # the slot freed by the expired interview + the new one
    assert len(refreshed["suggestions"]) == 2 and refreshed["purpose"] == "follow_up"


def test_overdue_outcome_flagged_once_and_never_missed(client, recruiter_token, candidate_token):
    application_id = application_ready_for_interview(client, recruiter_token, candidate_token)
    interview, _ = _book(client, recruiter_token, application_id)
    client.post(f"/api/interviews/{interview['id']}/respond", json={"response": "accept"},
                headers=auth(candidate_token))
    move_interview_to_past(interview["id"], minutes_ago=120)   # ended 60 minutes ago
    assert interview_service.mark_overdue_outcomes() == [interview["id"]]
    assert interview_service.mark_overdue_outcomes() == []
    assert _events(interview["id"], "outcome_overdue") == 1
    detail = client.get(f"/api/interviews/{interview['id']}", headers=auth(recruiter_token)).json()
    assert detail["status"] == "accepted" and detail["outcome_overdue"] is True  # NOT marked missed


def test_no_overdue_event_after_outcome_recorded(client, recruiter_token, candidate_token):
    application_id = application_ready_for_interview(client, recruiter_token, candidate_token)
    interview, _ = _book(client, recruiter_token, application_id)
    client.post(f"/api/interviews/{interview['id']}/respond", json={"response": "accept"},
                headers=auth(candidate_token))
    move_interview_to_past(interview["id"], minutes_ago=120)
    client.post(f"/api/interviews/{interview['id']}/outcome", json={"outcome": "completed"},
                headers=auth(recruiter_token))
    assert interview_service.mark_overdue_outcomes() == []
    assert _events(interview["id"], "outcome_overdue") == 0


def test_reschedule_and_cancel(client, recruiter_token, candidate_token):
    application_id = application_ready_for_interview(client, recruiter_token, candidate_token)
    interview, _ = _book(client, recruiter_token, application_id)
    add_slot(client, recruiter_token, 72)
    suggestions = client.post(f"/api/interviews/{interview['id']}/reschedule", json={"reason": "Clash"},
                              headers=auth(recruiter_token)).json()
    # the original slot is free again after rescheduling, plus the new one
    assert suggestions["purpose"] == "reschedule" and len(suggestions["suggestions"]) == 2
    new, _ = _book(client, recruiter_token, application_id, hours=150)
    assert new["attempt_type"] == "reschedule" and new["previous_interview_id"] == interview["id"]

    cancelled = client.post(f"/api/interviews/{new['id']}/cancel", json={"reason": "Role filled"},
                            headers=auth(recruiter_token)).json()
    assert cancelled["status"] == "cancelled"
    assert client.get(f"/api/applications/{application_id}", headers=auth(recruiter_token)).json()["status"] == "closed"
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Interview)) == 2  # both kept in history
