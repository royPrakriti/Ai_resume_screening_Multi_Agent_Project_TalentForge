"""The unified LangGraph workflow: checkpoints, re-screening history, retries and crash recovery."""

from sqlalchemy import select, text

from app import worker
from app.ai.workflow import workflow
from app.config import settings
from app.database import SessionLocal, engine
from app.models import Application, Notification, ScreeningResult
from conftest import apply, auth, create_job, screen_all


def _setup(client, recruiter_token, candidate_token) -> int:
    job = create_job(client, recruiter_token)
    return apply(client, candidate_token, job["id"]).json()["id"]


def _status(application_id: int) -> Application:
    with SessionLocal() as db:
        return db.get(Application, application_id)


def test_screening_pauses_at_human_review(client, recruiter_token, candidate_token):
    application_id = _setup(client, recruiter_token, candidate_token)
    assert screen_all() == [application_id]
    assert _status(application_id).status == "awaiting_review"
    node, payload = workflow.pending_interrupt(application_id)
    assert node == "recruiter_review" and payload["type"] == "review"


def test_rescreen_creates_new_run_and_keeps_history(client, recruiter_token, candidate_token):
    application_id = _setup(client, recruiter_token, candidate_token)
    screen_all()
    response = client.post(f"/api/applications/{application_id}/rescreen", headers=auth(recruiter_token))
    assert response.status_code == 202
    assert response.json() == {"application_id": application_id, "status": "rescreen_requested", "requested_run": 2}
    # cannot review while re-screening
    review = client.post(f"/api/applications/{application_id}/review", json={"decision": "proceed"},
                         headers=auth(recruiter_token))
    assert review.status_code == 409
    screen_all()
    runs = client.get(f"/api/applications/{application_id}/screenings", headers=auth(recruiter_token)).json()
    assert [r["run_number"] for r in runs] == [2, 1]
    assert _status(application_id).status == "awaiting_review"


def test_processing_again_never_duplicates_runs(client, recruiter_token, candidate_token):
    application_id = _setup(client, recruiter_token, candidate_token)
    screen_all()
    # Simulate a crash after the run was saved but before the status update: put it back into 'screening'
    with engine.begin() as conn:
        conn.execute(text("UPDATE applications SET status='screening' WHERE id=:id"), {"id": application_id})
    worker.process_screening(application_id)
    with SessionLocal() as db:
        runs = db.scalars(select(ScreeningResult).where(ScreeningResult.application_id == application_id)).all()
    assert len(runs) == 1
    assert _status(application_id).status == "awaiting_review"


def test_crash_mid_run_resumes_from_checkpoint(client, recruiter_token, candidate_token, monkeypatch):
    """Agent 1 finished and was saved, then the process 'crashed' in Agent 2A."""
    from app.ai.workflow import nodes

    application_id = _setup(client, recruiter_token, candidate_token)
    calls = {"screen": 0}
    original_screen = nodes.resume_screening_agent.screen_resume

    def counting_screen(*args):
        calls["screen"] += 1
        return original_screen(*args)

    original_recommend = nodes.candidate_intelligence_agent.recommend
    crashes = {"left": 1}

    def crash_once(*args):
        if crashes["left"]:
            crashes["left"] -= 1
            raise RuntimeError("simulated crash")
        return original_recommend(*args)

    monkeypatch.setattr(nodes.resume_screening_agent, "screen_resume", counting_screen)
    monkeypatch.setattr(nodes.candidate_intelligence_agent, "recommend", crash_once)

    from app import worker as w
    [claimed] = w.claim_applications(1)
    w.run_screening_task(claimed)                 # attempt 1 crashes inside Agent 2A
    app = _status(application_id)
    assert app.status == "submitted" and app.screening_attempts == 1  # released for retry
    assert "simulated crash" in app.last_screening_error

    screen_all()                                  # attempt 2 continues from the checkpoint
    app = _status(application_id)
    assert app.status == "awaiting_review" and app.screening_attempts == 2
    assert calls["screen"] == 1  # Agent 1 was NOT called again: completed work was not repeated


def test_three_failed_attempts_stall_then_manual_retry(client, recruiter_token, candidate_token, monkeypatch):
    application_id = _setup(client, recruiter_token, candidate_token)
    monkeypatch.setattr(workflow, "start", lambda app_id: (_ for _ in ()).throw(RuntimeError("database down")))
    screen_all()
    app = _status(application_id)
    assert app.status == "screening" and app.screening_attempts == settings.MAX_SCREENING_ATTEMPTS
    detail = client.get(f"/api/applications/{application_id}", headers=auth(recruiter_token)).json()
    assert detail["screening_state"]["stalled"] is True
    with SessionLocal() as db:
        assert db.scalar(select(Notification).where(Notification.type == "screening_stalled")) is not None
    assert worker.claim_applications(5) == []  # stalled applications are not claimed again

    monkeypatch.undo()
    retry = client.post(f"/api/applications/{application_id}/rescreen", headers=auth(recruiter_token))
    assert retry.status_code == 202 and retry.json()["requested_run"] == 1  # same run: none was produced
    screen_all()
    assert _status(application_id).status == "awaiting_review"


def test_ai_failure_is_a_completed_attempt(client, recruiter_token, candidate_token, monkeypatch):
    from app.ai import client as ai_client

    application_id = _setup(client, recruiter_token, candidate_token)
    monkeypatch.setattr(ai_client, "is_fake", lambda: False)
    monkeypatch.setattr(ai_client, "invoke_structured",
                        lambda *a, **k: (_ for _ in ()).throw(ai_client.AIError("AI service error: RateLimitError")))
    screen_all()
    app = _status(application_id)
    assert app.status == "awaiting_review" and app.screening_attempts == 1
    run = client.get(f"/api/applications/{application_id}", headers=auth(recruiter_token)).json()["latest_screening"]
    assert run["status"] == "failed" and "RateLimitError" in run["error_message"]
    with SessionLocal() as db:
        assert db.scalar(select(Notification).where(Notification.type == "screening_failed")) is not None


def test_startup_recovery_requeues_interrupted_work(client, recruiter_token, candidate_token):
    application_id = _setup(client, recruiter_token, candidate_token)
    assert worker.claim_applications(5) == [application_id]   # claimed, then the server "dies"
    worker.startup_recovery()
    assert _status(application_id).status == "submitted"
    screen_all()
    assert _status(application_id).status == "awaiting_review"


def test_worker_never_claims_more_than_capacity(client, recruiter_token, candidate_token):
    from conftest import register

    job = create_job(client, recruiter_token)
    for i in range(6):
        apply(client, register(client, f"c{i}@test.com"), job["id"])
    first = worker.claim_applications(4)
    assert len(first) == 4
    assert len(worker.claim_applications(4)) == 2
    assert worker.claim_applications(4) == []  # already-claimed applications are never claimed again
