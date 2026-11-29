"""Many applications through the REAL worker loop (AI stand-in, so this measures our code, not Azure).

Default: 60 applications so the test suite stays quick. To try 500:
    set LOAD_TEST_APPLICATIONS=500   (Windows)   then   python -m pytest tests/test_scalability.py -s
"""

import os
import time

from sqlalchemy import func, select

from app import worker
from app.ai.workflow import nodes
from app.config import settings
from app.database import SessionLocal
from app.models import Application, ScreeningResult
from conftest import apply, create_job, register

COUNT = int(os.environ.get("LOAD_TEST_APPLICATIONS", "60"))


def _counts():
    with SessionLocal() as db:
        return dict(db.execute(select(Application.status, func.count()).group_by(Application.status)).all())


def test_many_applications_processed_independently(client, recruiter_token, monkeypatch):
    job = create_job(client, recruiter_token)
    for i in range(COUNT):
        response = apply(client, register(client, f"load{i}@test.com", f"Load {i}"), job["id"])
        assert response.status_code == 201

    # One application always crashes: it must not stop the others
    with SessionLocal() as db:
        bad_id = db.scalar(select(Application.id).order_by(Application.id).limit(1).offset(COUNT // 2))
    original = nodes.screen_resume

    def sometimes_broken(state):
        if state["application_id"] == bad_id:
            raise RuntimeError("corrupted data for this one application")
        return original(state)

    monkeypatch.setattr(nodes, "screen_resume", sometimes_broken)
    # Rebuild the graph so it uses the patched node
    from app.ai.workflow import workflow
    workflow.close_workflow()
    workflow.init_workflow()

    monkeypatch.setattr(settings, "SCREENING_POLL_SECONDS", 1)
    started = time.monotonic()
    worker.start_worker()
    try:
        deadline = started + max(120, COUNT)
        while time.monotonic() < deadline:
            counts = _counts()
            if counts.get("awaiting_review", 0) == COUNT - 1 and counts.get("screening", 0) == 1:
                break
            time.sleep(0.5)
    finally:
        worker.stop_worker()
        monkeypatch.undo()
        workflow.close_workflow()
        workflow.init_workflow()

    elapsed = time.monotonic() - started
    counts = _counts()
    print(f"\n{COUNT} applications: {counts} in {elapsed:.1f}s "
          f"(max {settings.SCREENING_MAX_PARALLEL} in parallel, AI stand-in)")
    assert counts.get("awaiting_review") == COUNT - 1
    with SessionLocal() as db:
        bad = db.get(Application, bad_id)
        assert bad.status == "screening" and bad.screening_attempts == settings.MAX_SCREENING_ATTEMPTS  # stalled
        assert db.scalar(select(func.count()).select_from(ScreeningResult)) == COUNT - 1  # no duplicates
