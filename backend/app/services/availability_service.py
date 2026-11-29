"""Recruiter interview availability. The recruiter manages slots manually; nothing is invented."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, select, text
from sqlalchemy.orm import Session

from app.exceptions import AppError, not_found
from app.models import Interview, InterviewerAvailability
from app.models.enums import ACTIVE_INTERVIEW_STATUSES
from app.schemas.availability import AvailabilityCreate, AvailabilityOut

MIN_MINUTES, MAX_MINUTES = 15, 240
AVAILABILITY_LOCK_ID = 7301  # serialises slot creation so two overlapping slots can't be added at once


def _active_interview_for_slots(db: Session, slot_ids: list[int]) -> dict[int, int]:
    """slot_id -> id of the active (invited/accepted) interview booked on it."""
    if not slot_ids:
        return {}
    rows = db.execute(
        select(Interview.slot_id, Interview.id)
        .where(Interview.slot_id.in_(slot_ids), Interview.status.in_(ACTIVE_INTERVIEW_STATUSES))
    ).all()
    return {slot_id: interview_id for slot_id, interview_id in rows}


def _out(slot: InterviewerAvailability, booked: dict[int, int]) -> AvailabilityOut:
    return AvailabilityOut(
        id=slot.id, start_at=slot.start_at, end_at=slot.end_at, is_active=slot.is_active,
        is_booked=slot.id in booked, booked_interview_id=booked.get(slot.id), created_at=slot.created_at,
    )


def list_slots(db: Session, start: datetime | None, end: datetime | None, include_inactive: bool) -> list[AvailabilityOut]:
    query = select(InterviewerAvailability)
    if not include_inactive:
        query = query.where(InterviewerAvailability.is_active.is_(True))
    if start:
        query = query.where(InterviewerAvailability.end_at >= start)
    if end:
        query = query.where(InterviewerAvailability.start_at <= end)
    slots = db.scalars(query.order_by(InterviewerAvailability.start_at)).all()
    booked = _active_interview_for_slots(db, [s.id for s in slots])
    return [_out(slot, booked) for slot in slots]


def create_slot(db: Session, data: AvailabilityCreate) -> AvailabilityOut:
    now = datetime.now(timezone.utc)
    if data.start_at <= now:
        raise AppError(422, "SLOT_IN_PAST", "A slot must start in the future.")
    minutes = (data.end_at - data.start_at).total_seconds() / 60
    if not MIN_MINUTES <= minutes <= MAX_MINUTES:
        raise AppError(422, "VALIDATION_ERROR", f"A slot must last between {MIN_MINUTES} and {MAX_MINUTES} minutes.")

    # Lock held until commit: another request creating a slot waits here, so the overlap check is reliable
    db.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": AVAILABILITY_LOCK_ID})
    overlap = db.scalar(
        select(InterviewerAvailability.id).where(
            InterviewerAvailability.is_active.is_(True),
            InterviewerAvailability.start_at < data.end_at,
            InterviewerAvailability.end_at > data.start_at,
        ).limit(1)
    )
    if overlap:
        raise AppError(409, "SLOT_OVERLAP", "This slot overlaps an existing slot.", {"overlapping_slot_id": overlap})

    slot = InterviewerAvailability(start_at=data.start_at, end_at=data.end_at, is_active=True)
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return _out(slot, {})


def delete_slot(db: Session, slot_id: int) -> None:
    slot = db.scalar(select(InterviewerAvailability).where(InterviewerAvailability.id == slot_id).with_for_update())
    if slot is None:
        raise not_found("Slot")
    if _active_interview_for_slots(db, [slot.id]):
        raise AppError(409, "SLOT_ALREADY_BOOKED", "This slot has an active interview. Cancel or reschedule it first.")
    slot.is_active = False  # soft delete keeps interview history intact
    db.commit()


def free_slots(db: Session, now: datetime, limit: int = 50) -> list[dict]:
    """Future, active, unbooked slots, earliest first, as plain dicts for the AI and the graph state."""
    booked = select(Interview.slot_id).where(Interview.status.in_(ACTIVE_INTERVIEW_STATUSES))
    slots = db.scalars(
        select(InterviewerAvailability)
        .where(and_(InterviewerAvailability.is_active.is_(True),
                    InterviewerAvailability.start_at > now + timedelta(minutes=30),
                    InterviewerAvailability.id.not_in(booked)))
        .order_by(InterviewerAvailability.start_at)
        .limit(limit)
    ).all()
    return [{"slot_id": s.id, "start_at": s.start_at.isoformat(), "end_at": s.end_at.isoformat()} for s in slots]


def lock_free_slot(db: Session, slot_id: int, now: datetime) -> InterviewerAvailability:
    """Lock a slot for booking inside the caller's transaction, or raise a clear error."""
    slot = db.scalar(select(InterviewerAvailability).where(InterviewerAvailability.id == slot_id).with_for_update())
    if slot is None or not slot.is_active or slot.start_at <= now:
        raise AppError(409, "SLOT_NOT_AVAILABLE", "This slot is not available (removed, in the past or not found).")
    if _active_interview_for_slots(db, [slot.id]):
        raise AppError(409, "SLOT_ALREADY_BOOKED", "This interview slot has already been booked.")
    return slot
