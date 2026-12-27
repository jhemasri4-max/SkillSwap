from __future__ import annotations

from datetime import date, datetime, time

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    partner_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    exchange_request_id: Mapped[int | None] = mapped_column(ForeignKey("exchange_requests.id"), nullable=True, index=True)
    skill_offered_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id"), nullable=True)
    skill_requested_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id"), nullable=True)
    session_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_time: Mapped[time | None] = mapped_column(nullable=True)
    end_time: Mapped[time | None] = mapped_column(nullable=True)
    meeting_link: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic: Mapped[str | None] = mapped_column(String(200), nullable=True)
    exchange_mode: Mapped[str | None] = mapped_column(String(20), nullable=True)
    location: Mapped[str | None] = mapped_column(Text, nullable=True)
    starts_at_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completion_confirmed_by_user: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    completion_confirmed_by_partner: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), default="scheduled", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(foreign_keys="Session.user_id")
    partner_user: Mapped["User"] = relationship(foreign_keys="Session.partner_user_id")
