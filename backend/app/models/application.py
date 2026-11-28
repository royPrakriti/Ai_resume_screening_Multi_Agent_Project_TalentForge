from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("candidate_id", "job_id", name="uq_applications_candidate_job"),
        CheckConstraint("follow_up_count BETWEEN 0 AND 1", name="ck_applications_follow_up_count"),
        CheckConstraint("requested_screening_run >= 1", name="ck_applications_requested_run"),
        Index("ix_applications_status_updated", "status", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="submitted", server_default="submitted")
    follow_up_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    requested_screening_run: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    screening_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    screening_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_screening_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    candidate = relationship("User")
    job = relationship("Job")
    resume = relationship("Resume", back_populates="application", uselist=False)
