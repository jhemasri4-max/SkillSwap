from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class SkillAcquisition(Base):
    __tablename__ = "skill_acquisitions"
    __table_args__ = (
        UniqueConstraint(
            "exchange_request_id",
            "user_id",
            "skill_id",
            name="uq_skill_acquisition_exchange_user_skill",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exchange_request_id: Mapped[int] = mapped_column(ForeignKey("exchange_requests.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id"), nullable=False)
    proficiency_level: Mapped[str] = mapped_column(String(50), nullable=False, default="Beginner")
    was_already_teaching: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    exchange_request: Mapped["ExchangeRequest"] = relationship()
    user: Mapped["User"] = relationship()
    skill: Mapped["Skill"] = relationship()
