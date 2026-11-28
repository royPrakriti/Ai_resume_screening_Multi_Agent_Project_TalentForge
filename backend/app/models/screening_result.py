from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ScreeningResult(Base):
    """One AI evaluation run. Never overwritten (CONTRACTS.md section 3.6)."""

    __tablename__ = "screening_results"
    __table_args__ = (UniqueConstraint("application_id", "run_number", name="uq_screening_results_run"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), nullable=False)
    run_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    job_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    report: Mapped[dict | None] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(40))
    priority: Mapped[str | None] = mapped_column(String(10))
    recommendation: Mapped[dict | None] = mapped_column(JSONB)
    recommendation_error: Mapped[str | None] = mapped_column(Text)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    recommended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
