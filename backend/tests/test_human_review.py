from app.ai.workflow import workflow
from conftest import add_slot, apply, auth, create_job, screen_all


def _screened(client, recruiter_token, candidate_token) -> int:
    job = create_job(client, recruiter_token)
    application_id = apply(client, candidate_token, job["id"]).json()["id"]
    screen_all()
    return application_id


def test_proceed_returns_slot_suggestions(client, recruiter_token, candidate_token):
    application_id = _screened(client, recruiter_token, candidate_token)
    for hours in (30, 50, 70, 90):
        add_slot(client, recruiter_token, hours)
    response = client.post(f"/api/applications/{application_id}/review", json={"decision": "proceed", "note": "Good"},
                           headers=auth(recruiter_token))
    assert response.status_code == 200
    body = response.json()
    assert body["application_status"] == "interviewing"
    suggestions = body["slot_suggestions"]
    assert suggestions["purpose"] == "initial" and len(suggestions["suggestions"]) == 3
    assert workflow.pending_interrupt(application_id)[0] == "confirm_slot"


def test_no_slots_gives_clear_message_and_refresh(client, recruiter_token, candidate_token):
    application_id = _screened(client, recruiter_token, candidate_token)
    body = client.post(f"/api/applications/{application_id}/review", json={"decision": "proceed"},
                       headers=auth(recruiter_token)).json()
    assert body["slot_suggestions"]["suggestions"] == []
    assert "No free slots" in body["slot_suggestions"]["message"]
    add_slot(client, recruiter_token, 40)
    refreshed = client.post(f"/api/applications/{application_id}/slot-suggestions/refresh",
                            headers=auth(recruiter_token)).json()
    assert len(refreshed["suggestions"]) == 1


def test_hold_then_decide_later(client, recruiter_token, candidate_token):
    application_id = _screened(client, recruiter_token, candidate_token)
    hold = client.post(f"/api/applications/{application_id}/review", json={"decision": "hold"},
                       headers=auth(recruiter_token))
    assert hold.json()["application_status"] == "on_hold"
    assert workflow.pending_interrupt(application_id)[0] == "recruiter_review"  # still waiting for a human
    hold_again = client.post(f"/api/applications/{application_id}/review", json={"decision": "hold"},
                             headers=auth(recruiter_token))
    assert hold_again.status_code == 200
    reject = client.post(f"/api/applications/{application_id}/review", json={"decision": "do_not_proceed"},
                         headers=auth(recruiter_token))
    assert reject.json()["application_status"] == "not_proceeding"
    detail = client.get(f"/api/applications/{application_id}", headers=auth(recruiter_token)).json()
    assert [r["decision"] for r in detail["reviews"]] == ["do_not_proceed", "hold", "hold"]
    assert workflow.get_state(application_id).next == ()  # workflow ended


def test_rejection_is_human_and_candidate_notified(client, recruiter_token, candidate_token):
    application_id = _screened(client, recruiter_token, candidate_token)
    client.post(f"/api/applications/{application_id}/review", json={"decision": "do_not_proceed"},
                headers=auth(recruiter_token))
    notes = client.get("/api/notifications", headers=auth(candidate_token)).json()["items"]
    assert {n["type"] for n in notes} == {"application_received", "application_not_selected"}
    mine = client.get(f"/api/applications/mine/{application_id}", headers=auth(candidate_token)).json()
    assert mine["stage"] == "not_selected"
    # a decision cannot be changed afterwards
    again = client.post(f"/api/applications/{application_id}/review", json={"decision": "proceed"},
                        headers=auth(recruiter_token))
    assert again.status_code == 409


def test_cannot_schedule_before_approval(client, recruiter_token, candidate_token):
    application_id = _screened(client, recruiter_token, candidate_token)
    slot = add_slot(client, recruiter_token)
    response = client.post(f"/api/applications/{application_id}/interviews",
                           json={"slot_id": slot["id"], "meeting_details": "Teams"}, headers=auth(recruiter_token))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"
