"""SLA module: configurable policies and active/paused/breached timers."""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SLAActivityType(str, enum.Enum):
    """Hiring activities governed by an SLA policy."""

    INTERVIEW_FEEDBACK = "interview_feedback"
    CANDIDATE_STATUS_UPDATE = "candidate_status_update"
    DECISION_COMMUNICATION = "decision_communication"
    CANCELLATION_NOTICE = "cancellation_notice"


class SLAEntityType(str, enum.Enum):
    """Target entity type for an SLA timer."""

    APPLICATION = "application"
    INTERVIEW = "interview"
    REQUISITION = "requisition"


class SLATimerStatus(str, enum.Enum):
    """Lifecycle status of an SLA timer."""

    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    BREACHED = "breached"
    CANCELLED = "cancelled"


class SLAPolicy(Base):
    """Configurable SLA rule."""

    __tablename__ = "sla_policies"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    activity_type: Mapped[SLAActivityType] = mapped_column(
        Enum(SLAActivityType, name="sla_activity_type", native_enum=False),
        nullable=False,
        index=True,
    )
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    business_days_only: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    pause_on_candidate_wait: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class SLATimer(Base):
    """Tracked SLA deadline instance for a specific entity and stakeholder."""

    __tablename__ = "sla_timers"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    policy_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("sla_policies.id"), index=True, nullable=False
    )
    entity_type: Mapped[SLAEntityType] = mapped_column(
        Enum(SLAEntityType, name="sla_entity_type", native_enum=False),
        nullable=False,
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True, nullable=False)
    responsible_stakeholder_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("stakeholders.id"), index=True, nullable=True
    )
    status: Mapped[SLATimerStatus] = mapped_column(
        Enum(SLATimerStatus, name="sla_timer_status", native_enum=False),
        default=SLATimerStatus.ACTIVE,
        nullable=False,
        index=True,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accumulated_pause_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    breached_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Holiday(Base):
    """Configured company or regional holiday skipped by business-day SLA timers."""

    __tablename__ = "holidays"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    holiday_date: Mapped[date] = mapped_column(Date, unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    region: Mapped[str] = mapped_column(String(64), default="global", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
