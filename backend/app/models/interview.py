from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

ACTIVE = text("status IN ('invited', 'accepted')")


class Interview(Base):
    __tablename__ = "interviews"
    __table_args__ = (
        # No double booking of a slot
        Index("uq_interviews_active_slot", "slot_id", unique=True, postgresql_where=ACTIVE),
        # At most one active interview per application
        Index("uq_interviews_active_application", "application_id", unique=True, postgresql_where=ACTIVE),
        # At most one follow-up per application
        Index("uq_interviews_one_follow_up", "application_id", unique=True,
              postgresql_where=text("attempt_type = 'follow_up'")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), nullable=False)
    slot_id: Mapped[int] = mapped_column(ForeignKey("interviewer_availability.id"), nullable=False)
    attempt_type: Mapped[str] = mapped_column(String(20), nullable=False)
    previous_interview_id: Mapped[int | None] = mapped_column(ForeignKey("interviews.id"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="invited", server_default="invited")
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    meeting_details: Mapped[str] = mapped_column(Text, nullable=False)
    invited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    outcome_notes: Mapped[str | None] = mapped_column(Text)
    ai_tracking_note: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    application = relationship("Application")
