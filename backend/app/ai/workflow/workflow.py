"""Builds the ONE unified LangGraph workflow and offers simple helpers to run it.

- One thread per application: thread_id = "application-{id}" (independent state, no shared mutable state).
- Checkpoints are saved in PostgreSQL, so a paused workflow survives restarts.
- In this single process, a small lock per thread stops two runs of the same application at once.
"""

import logging
import threading

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.ai.workflow import nodes
from app.ai.workflow.state import WorkflowState, initial_state
from app.config import settings

logger = logging.getLogger(__name__)

_graph = None
_pool: ConnectionPool | None = None
_locks = [threading.Lock() for _ in range(64)]  # application_id % 64 -> lock


def build_graph() -> StateGraph:
    graph = StateGraph(WorkflowState)
    graph.add_node("screen_resume", nodes.screen_resume)
    graph.add_node("recommend_candidate", nodes.recommend_candidate)
    graph.add_node("recruiter_review", nodes.recruiter_review)
    graph.add_node("suggest_slots", nodes.suggest_slots)
    graph.add_node("confirm_slot", nodes.confirm_slot)
    graph.add_node("wait_for_event", nodes.wait_for_event)
    graph.add_node("track_interview", nodes.track_interview)

    graph.add_edge(START, "screen_resume")
    graph.add_edge("screen_resume", "recommend_candidate")
    graph.add_edge("recommend_candidate", "recruiter_review")
    graph.add_conditional_edges("recruiter_review", nodes.route_after_review,
                                ["screen_resume", "suggest_slots", "recruiter_review", END])
    graph.add_edge("suggest_slots", "confirm_slot")
    graph.add_edge("confirm_slot", "track_interview")
    graph.add_edge("wait_for_event", "track_interview")
    graph.add_conditional_edges("track_interview", nodes.route_after_tracking,
                                ["suggest_slots", "wait_for_event", END])
    return graph


def init_workflow() -> None:
    """Called once at startup: open the checkpoint connection pool, create its tables, compile the graph."""
    global _graph, _pool
    if _graph is not None:
        return
    _pool = ConnectionPool(
        settings.checkpoint_database_url,
        min_size=1,
        max_size=settings.SCREENING_MAX_PARALLEL + 4,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        open=True,
    )
    checkpointer = PostgresSaver(_pool)
    checkpointer.setup()  # creates LangGraph's own tables if missing
    _graph = build_graph().compile(checkpointer=checkpointer)
    logger.info("Workflow ready")


def close_workflow() -> None:
    global _graph, _pool
    if _pool is not None:
        _pool.close()
    _graph, _pool = None, None


def _config(application_id: int) -> dict:
    return {"configurable": {"thread_id": f"application-{application_id}"}}


def _get_graph():
    if _graph is None:
        raise RuntimeError("Workflow not initialised")
    return _graph


def get_state(application_id: int):
    return _get_graph().get_state(_config(application_id))


def has_checkpoint(application_id: int) -> bool:
    return get_state(application_id).created_at is not None


def pending_interrupt(application_id: int) -> tuple[str | None, dict | None]:
    """(node name, payload) of the pause the thread is waiting at, or (next node, None) if not paused."""
    snapshot = get_state(application_id)
    for task in snapshot.tasks:
        if task.interrupts:
            return task.name, task.interrupts[0].value
    return (snapshot.next[0] if snapshot.next else None), None


def start(application_id: int) -> None:
    with _locks[application_id % 64]:
        _get_graph().invoke(initial_state(application_id), _config(application_id))


def continue_run(application_id: int) -> None:
    """Continue a thread that stopped mid-run (crash) from its last checkpoint."""
    with _locks[application_id % 64]:
        _get_graph().invoke(None, _config(application_id))


def resume(application_id: int, value: dict) -> None:
    with _locks[application_id % 64]:
        _get_graph().invoke(Command(resume=value), _config(application_id))


def safe_resume(application_id: int, value: dict) -> bool:
    """Resume after a committed database change. A failure is logged, never raised (CONTRACTS.md 6.5 rule 3)."""
    try:
        resume(application_id, value)
        return True
    except Exception:
        logger.exception("Workflow resume failed for application %s (%s)", application_id, value)
        return False
