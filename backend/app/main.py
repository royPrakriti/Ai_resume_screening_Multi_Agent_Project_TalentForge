"""FastAPI application entry point.

Run from the backend folder (ONE process only — never add --workers):
    uvicorn app.main:app --reload
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

import app.models  # noqa: F401  (registers every table with Base.metadata)
from app import worker
from app.ai import client
from app.ai.workflow import workflow
from app.config import settings
from app.database import Base, check_database_connection, engine
from app.exceptions import register_exception_handlers
from app.routers import (
    applications,
    auth,
    availability,
    candidates,
    dashboard,
    interviews,
    jobs,
    notifications,
    reviews,
    screening,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # ---- startup ----
    Base.metadata.create_all(engine)  # creates missing tables only; never alters or drops
    workflow.init_workflow()          # LangGraph checkpoint tables + compiled graph
    if client.is_fake():
        logger.warning("AI_PROVIDER=fake: running in DEMO MODE without a real AI model")
    if settings.WORKER_ENABLED:
        worker.start_worker()
    yield
    # ---- shutdown ----
    if settings.WORKER_ENABLED:
        worker.stop_worker()
    workflow.close_workflow()


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)
register_exception_handlers(app)

for module in (auth, candidates, jobs, applications, screening, reviews, availability, interviews,
               notifications, dashboard):
    app.include_router(module.router, prefix="/api")


@app.get("/api/health", tags=["Health"])
def health_check():
    """Report whether the API is running, the database is reachable, and which AI mode is active."""
    if check_database_connection():
        return {"status": "ok", "database": "ok", "ai_provider": settings.AI_PROVIDER}
    return JSONResponse(status_code=503,
                        content={"status": "degraded", "database": "unavailable", "ai_provider": settings.AI_PROVIDER})
