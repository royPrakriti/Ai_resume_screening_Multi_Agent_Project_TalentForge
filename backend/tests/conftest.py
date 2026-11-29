"""Shared test setup.

Tests use a SEPARATE database called recruitment_test (created automatically on the same PostgreSQL
server as your .env DATABASE_URL), a stand-in for the Azure AI call (tests/fake_ai.py, so tests run offline
and never use your Azure quota), and the worker switched off (tests drive it directly).
Your real recruitment_db is never touched.
"""

import io
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

# ---- configure the environment BEFORE the app is imported ----
_env = dotenv_values(BACKEND_DIR / ".env")
_base_url = os.environ.get("TEST_DATABASE_URL") or _env.get("DATABASE_URL", "")
if not _base_url:
    raise RuntimeError("Set DATABASE_URL in backend/.env (tests use the same server with a 'recruitment_test' database)")
TEST_DB_URL = _base_url.rsplit("/", 1)[0] + "/recruitment_test"
os.environ.update({
    "DATABASE_URL": TEST_DB_URL,
    "JWT_SECRET": "test-secret-not-for-production-0123456789",
    # Dummy Azure values: the real call is replaced by tests/fake_ai.py, so these are never used
    "AZURE_OPENAI_ENDPOINT": "https://test.invalid/",
    "AZURE_OPENAI_API_KEY": "test-key",
    "AZURE_OPENAI_API_VERSION": "2025-04-01-preview",
    "AZURE_OPENAI_DEPLOYMENT": "test-deployment",
    "WORKER_ENABLED": "false",
    "RESUME_STORAGE_DIR": tempfile.mkdtemp(prefix="test_resumes_"),
})


def _ensure_test_database() -> None:
    import psycopg

    admin_url = TEST_DB_URL.replace("postgresql+psycopg://", "postgresql://").rsplit("/", 1)[0] + "/postgres"
    with psycopg.connect(admin_url, autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = 'recruitment_test'").fetchone():
            conn.execute("CREATE DATABASE recruitment_test")


_ensure_test_database()

import docx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.utils.security import hash_password  # noqa: E402

APP_TABLES = ("notifications, interview_events, interviews, interviewer_availability, review_actions, "
              "screening_results, resumes, applications, jobs, candidate_profiles, users")
CHECKPOINT_TABLES = ("checkpoints", "checkpoint_writes", "checkpoint_blobs")


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:  # runs startup: create_all + workflow init
        yield test_client


@pytest.fixture(autouse=True)
def offline_ai(monkeypatch):
    """Every test uses the stand-in instead of calling Azure. A test may patch it again to simulate failures."""
    from app.ai import client as ai_client
    from fake_ai import fake_invoke_structured

    monkeypatch.setattr(ai_client, "invoke_structured", fake_invoke_structured)


@pytest.fixture(autouse=True)
def clean_database(client):
    """Every test starts with empty tables."""
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {APP_TABLES} RESTART IDENTITY CASCADE"))
        for table in CHECKPOINT_TABLES:
            conn.execute(text(f"TRUNCATE {table}"))
    yield


# ------------------------------------------------ helpers ------------------------------------------------

def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def recruiter_token(client) -> str:
    with SessionLocal() as db:
        db.add(User(email="recruiter@test.com", full_name="Rita Recruiter", role="recruiter",
                    password_hash=hash_password("recruiter-pass")))
        db.commit()
    response = client.post("/api/auth/login", json={"email": "recruiter@test.com", "password": "recruiter-pass"})
    return response.json()["access_token"]


def register(client, email: str, name: str = "Test Candidate") -> str:
    client.post("/api/auth/register", json={"email": email, "password": "candidate-pass", "full_name": name})
    return client.post("/api/auth/login", json={"email": email, "password": "candidate-pass"}).json()["access_token"]


@pytest.fixture
def candidate_token(client) -> str:
    return register(client, "alice@test.com", "Alice Candidate")


JOB = {
    "title": "Backend Python Developer",
    "description": "Build and maintain REST APIs for our recruitment products.",
    "location": "Remote",
    "employment_type": "full_time",
    "experience_level": "mid",
    "requirements": [
        {"text": "Python backend development", "is_essential": True},
        {"text": "REST API design", "is_essential": True},
        {"text": "PostgreSQL databases", "is_essential": False},
    ],
}

RESUME_LINES = [
    "Alice Candidate - Software Engineer",
    "Four years of Python backend development building services for an online retailer.",
    "Designed REST API endpoints used by mobile and web clients, with versioning and authentication.",
    "Built reporting features on PostgreSQL databases with careful indexing and query tuning.",
    "Project: open-source Python library for background job scheduling with 300 GitHub stars.",
]


def make_docx(lines: list[str] = RESUME_LINES) -> bytes:
    document = docx.Document()
    for line in lines:
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_pdf(lines: list[str] = RESUME_LINES) -> bytes:
    """A minimal valid text PDF, built by hand so no extra library is needed."""
    text_ops = "BT /F1 11 Tf 50 780 Td 14 TL " + " ".join(
        "(" + line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj T*" for line in lines
    ) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(text_ops)} >>\nstream\n{text_ops}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


def create_job(client, recruiter_token: str, **changes) -> dict:
    response = client.post("/api/jobs", json={**JOB, **changes}, headers=auth(recruiter_token))
    assert response.status_code == 201, response.text
    return response.json()


def apply(client, candidate_token: str, job_id: int, content: bytes | None = None, filename: str = "cv.docx"):
    return client.post("/api/applications", data={"job_id": str(job_id)},
                       files={"resume": (filename, content or make_docx(), "application/octet-stream")},
                       headers=auth(candidate_token))


def screen_all():
    """Run the worker's screening step synchronously for every queued application."""
    from app import worker

    processed = []
    while ids := worker.claim_applications(10):
        for application_id in ids:
            worker.run_screening_task(application_id)
            processed.append(application_id)
    return processed


def add_slot(client, recruiter_token: str, hours_from_now: float = 48, minutes: int = 60) -> dict:
    start = datetime.now(timezone.utc) + timedelta(hours=hours_from_now)
    response = client.post("/api/availability", headers=auth(recruiter_token), json={
        "start_at": start.isoformat(), "end_at": (start + timedelta(minutes=minutes)).isoformat()})
    assert response.status_code == 201, response.text
    return response.json()


def application_ready_for_interview(client, recruiter_token: str, candidate_token: str) -> int:
    """Apply, screen, and approve (PROCEED). Returns the application id."""
    job = create_job(client, recruiter_token)
    application_id = apply(client, candidate_token, job["id"]).json()["id"]
    screen_all()
    response = client.post(f"/api/applications/{application_id}/review", json={"decision": "proceed"},
                           headers=auth(recruiter_token))
    assert response.status_code == 200, response.text
    return application_id


def move_interview_to_past(interview_id: int, minutes_ago: int = 90) -> None:
    """Tests can't wait for real time, so they move the interview into the past."""
    with engine.begin() as conn:
        conn.execute(text("UPDATE interviews SET start_at = now() - make_interval(mins => :m), "
                          "end_at = now() - make_interval(mins => :m) + interval '60 minutes', "
                          "updated_at = now() - interval '10 minutes' WHERE id = :id"),
                     {"m": minutes_ago, "id": interview_id})
