"""The workflow state: what LangGraph saves in each checkpoint for one application.

Only IDs and small routing values live here. All business data stays in our own tables.
"""

from typing import TypedDict


class WorkflowState(TypedDict, total=False):
    application_id: int
    screening_result_id: int | None   # run produced by the latest screening
    slot_purpose: str | None          # initial | reschedule | follow_up
    current_interview_id: int | None  # latest interview the graph has seen
    slots_requested: bool             # recruiter pressed refresh; cleared by suggest_slots
    slot_payload: dict | None         # suggestions shown at the confirm_slot pause


def initial_state(application_id: int) -> WorkflowState:
    return {
        "application_id": application_id,
        "screening_result_id": None,
        "slot_purpose": None,
        "current_interview_id": None,
        "slots_requested": False,
        "slot_payload": None,
    }
