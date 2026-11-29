"""Background worker (CONTRACTS.md section 9).

One worker-loop thread + at most SCREENING_MAX_PARALLEL screening task threads. Standard library only.
PostgreSQL is the queue: the worker claims only as many applications as it can start right now.

Run the backend as ONE process (no --workers). A PostgreSQL advisory lock makes sure that even if two
copies are started by mistake, only one worker does any work.
"""

import logging
import threading
import time
from datetime import datetime, timedelta, timezone

import psycopg
from sqlalchemy import select, update

from app.ai.workflow import workflow
from app.config import settings
from app.database import SessionLocal
from app.models import Application, ScreeningResult
from app.models.enums import SCREENING_QUEUE_STATUSES, ApplicationStatus
from app.services import interview_service, notification_service

logger = logging.getLogger("app.worker")

WORKER_LOCK_ID = 7300  # fixed number for pg_try_advisory_lock

_worker_thread: threading.Thread | None = None
_stop = threading.Event()
_running: dict[int, threading.Thread] = {}  # application_id -> task thread (only touched by the loop thread)


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ============================================ lifecycle (9.2) ============================================

def start_worker() -> None:
    """Called from FastAPI startup. Does nothing if the worker is already running in this process."""
    global _worker_thread
    if _worker_thread is not None and _worker_thread.is_alive():
        logger.warning("Worker already running; not starting a second one")
        return
    _stop.clear()
    _worker_thread = threading.Thread(target=_worker_main, name="worker-loop", daemon=True)
    _worker_thread.start()


def stop_worker() -> None:
    """Called from FastAPI shutdown: stop claiming, wait briefly for running tasks, then exit."""
    global _worker_thread
    _stop.set()
    if _worker_thread is not None:
        _worker_thread.join(timeout=15)
    deadline = time.monotonic() + settings.SHUTDOWN_GRACE_SECONDS
    for application_id, thread in list(_running.items()):
        thread.join(timeout=max(0.0, deadline - time.monotonic()))
    unfinished = [a for a, t in _running.items() if t.is_alive()]
    if unfinished:
        # Daemon threads end with the process; startup recovery picks these applications up next time
        logger.warning("Shutdown: abandoning running screening tasks for applications %s", unfinished)
    _worker_thread = None


def _worker_main() -> None:
    lock_conn = None
    try:
        # 1. Get the advisory lock (only one worker in the whole system may run)
        while not _stop.is_set():
            lock_conn = _try_advisory_lock()
            if lock_conn is not None:
                break
            logger.warning("Another worker holds the lock; retrying in %ss", settings.SCREENING_POLL_SECONDS)
            _stop.wait(settings.SCREENING_POLL_SECONDS)
        if _stop.is_set():
            return
        logger.info("Worker started (max %s parallel screenings)", settings.SCREENING_MAX_PARALLEL)

        # 2. Startup recovery (9.7)
        _safe(startup_recovery)

        # 3. Main loop (9.3)
        last_time_check = 0.0
        while not _stop.is_set():
            _forget_finished_tasks()
            _safe(stuck_check)
            _safe(_claim_and_start)
            if time.monotonic() - last_time_check >= settings.TIME_CHECK_SECONDS:
                run_time_checks()
                last_time_check = time.monotonic()
            _stop.wait(settings.SCREENING_POLL_SECONDS)
    finally:
        if lock_conn is not None:
            lock_conn.close()  # releases the advisory lock
        logger.info("Worker stopped")


def _try_advisory_lock():
    try:
        conn = psycopg.connect(settings.checkpoint_database_url, autocommit=True)
        if conn.execute("SELECT pg_try_advisory_lock(%s)", (WORKER_LOCK_ID,)).fetchone()[0]:
            return conn
        conn.close()
    except Exception:
        logger.exception("Could not check the worker lock")
    return None


def _safe(step) -> None:
    try:
        step()
    except Exception:
        logger.exception("Worker step %s failed; continuing", step.__name__)


def _forget_finished_tasks() -> None:
    for application_id, thread in list(_running.items()):
        if not thread.is_alive():
            del _running[application_id]


# ============================================ claiming (9.4) ============================================

def claim_applications(limit: int) -> list[int]:
    """Claim up to `limit` queued applications in one transaction. Each claim = one processing attempt."""
    if limit <= 0:
        return []
    with SessionLocal() as db:
        ids = db.scalars(
            select(Application.id)
            .where(Application.status.in_(SCREENING_QUEUE_STATUSES))
            .order_by(Application.updated_at, Application.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
        if ids:
            db.execute(update(Application).where(Application.id.in_(ids)).values(
                status=ApplicationStatus.SCREENING, screening_started_at=_now(),
                screening_attempts=Application.screening_attempts + 1, updated_at=_now(),
            ))
        db.commit()
    return list(ids)


def _claim_and_start() -> None:
    free = settings.SCREENING_MAX_PARALLEL - len(_running)
    for application_id in claim_applications(free):
        thread = threading.Thread(target=run_screening_task, args=(application_id,),
                                  name=f"screening-{application_id}", daemon=True)
        _running[application_id] = thread
        thread.start()


# ========================================== screening task (9.5) ==========================================

def run_screening_task(application_id: int) -> None:
    """Process one claimed application. Never raises: failures go to release_or_stall."""
    try:
        process_screening(application_id)
    except Exception as exc:
        logger.exception("Screening task failed for application %s", application_id)
        release_or_stall(application_id, f"{type(exc).__name__}: {exc}"[:500])


def process_screening(application_id: int) -> None:
    """Decide from the checkpoint what still needs to run, so finished work is never repeated."""
    with SessionLocal() as db:
        application = db.get(Application, application_id)
        if application is None or application.status != ApplicationStatus.SCREENING:
            return
        requested_run = application.requested_screening_run

    if not workflow.has_checkpoint(application_id):
        workflow.start(application_id)
    else:
        node, payload = workflow.pending_interrupt(application_id)
        if node is not None and payload is None:
            # Stopped mid-run (crash): continue from the last checkpoint until the next pause
            workflow.continue_run(application_id)
            node, payload = workflow.pending_interrupt(application_id)
        if node == "recruiter_review" and not _run_exists(application_id, requested_run):
            workflow.resume(application_id, {"action": "rescreen"})
        # else: paused at recruiter_review with the run already saved -> nothing to run

    node, _payload = workflow.pending_interrupt(application_id)
    if node != "recruiter_review" or not _run_exists(application_id, requested_run):
        raise RuntimeError(f"Workflow did not reach the review step (at: {node})")

    with SessionLocal() as db:
        moved = db.execute(update(Application).where(
            Application.id == application_id, Application.status == ApplicationStatus.SCREENING
        ).values(status=ApplicationStatus.AWAITING_REVIEW, last_screening_error=None, updated_at=_now())).rowcount
        run = db.scalar(select(ScreeningResult).where(ScreeningResult.application_id == application_id,
                                                      ScreeningResult.run_number == requested_run))
        if moved and run.status == "failed":
            notification_service.notify_recruiter(
                db, "screening_failed", "Screening failed",
                f"AI screening failed for application #{application_id}. You can review it manually or re-screen.",
                f"screening:{run.id}:failed", f"/recruiter/applications/{application_id}",
            )
        db.commit()


def _run_exists(application_id: int, run_number: int) -> bool:
    with SessionLocal() as db:
        return db.scalar(select(ScreeningResult.id).where(ScreeningResult.application_id == application_id,
                                                          ScreeningResult.run_number == run_number)) is not None


# ======================================= retry limit and recovery (9.6, 9.7) =======================================

def release_or_stall(application_id: int, error: str) -> str:
    """After a processing failure: back to the queue (attempts < max) or stalled. Returns what happened."""
    with SessionLocal() as db:
        application = db.scalar(select(Application).where(Application.id == application_id).with_for_update())
        if application is None or application.status != ApplicationStatus.SCREENING:
            return "skipped"
        application.last_screening_error = error
        if application.screening_attempts < settings.MAX_SCREENING_ATTEMPTS:
            application.status = (ApplicationStatus.SUBMITTED if application.requested_screening_run == 1
                                  else ApplicationStatus.RESCREEN_REQUESTED)
            application.updated_at = _now()  # back of the queue
            outcome = "released"
        else:
            notification_service.notify_recruiter(
                db, "screening_stalled", "Screening stalled",
                f"Screening for application #{application_id} failed {application.screening_attempts} times. "
                f"Use Re-screen to try again.",
                f"application:{application_id}:screening_stalled:{application.requested_screening_run}",
                f"/recruiter/applications/{application_id}",
            )
            outcome = "stalled"
        db.commit()
    logger.warning("Application %s %s after error: %s", application_id, outcome, error)
    return outcome


def startup_recovery() -> None:
    """Every application in 'screening' at startup was interrupted (no task can be running yet)."""
    with SessionLocal() as db:
        ids = db.scalars(select(Application.id).where(Application.status == ApplicationStatus.SCREENING)).all()
    for application_id in ids:
        release_or_stall(application_id, "Interrupted by shutdown or crash")


def stuck_check() -> None:
    cutoff = _now() - timedelta(minutes=settings.STUCK_SCREENING_MINUTES)
    with SessionLocal() as db:
        ids = db.scalars(select(Application.id).where(
            Application.status == ApplicationStatus.SCREENING,
            Application.screening_started_at < cutoff,
            Application.screening_attempts < settings.MAX_SCREENING_ATTEMPTS,
        )).all()
    for application_id in ids:
        if application_id not in _running:
            release_or_stall(application_id, "Stuck: no progress for too long")


# ========================================= time checks (9.8 - 9.10) =========================================

def run_time_checks(now: datetime | None = None) -> None:
    _safe(lambda: interview_service.expire_due_invitations(now))
    _safe(lambda: interview_service.mark_overdue_outcomes(now))
    _safe(lambda: resync_missed_interviews(now))


def resync_missed_interviews(now: datetime | None = None) -> None:
    """Repair workflows that missed a resume, so every missed interview gets its Agent 3 note."""
    from app.ai.agents import interview_tracking_agent
    from app.models import Interview

    for application_id, interview_id in interview_service.missed_interviews_needing_resync(now):
        try:
            node, _payload = workflow.pending_interrupt(application_id)
            if node is not None:
                workflow.resume(application_id, {"event": "resync", "interview_id": interview_id})
            else:  # the thread has already finished: run Agent 3 directly
                with SessionLocal() as db:
                    interview = db.get(Interview, interview_id)
                    application = db.get(Application, application_id)
                    eligible = interview_service.follow_up_eligible(db, interview, application)
                    context = interview_service.tracking_context(db, interview, application)
                note = interview_tracking_agent.assess_missed_interview(context, eligible)
                interview_service.save_tracking_note(interview_id, note)
        except Exception:
            logger.exception("Resync failed for application %s", application_id)
