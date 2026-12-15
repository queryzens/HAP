"""Accountability module: configurable scoring rules, evidence ledger, and appeals."""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

_JSONType = JSON().with_variant(JSONB(), "postgresql")


class SubjectGroup(str, enum.Enum):
    """Stakeholder group governed by accountability scoring."""

    RECRUITER = "recruiter"
    INTERVIEWER = "interviewer"
    CANDIDATE = "candidate"


class IncidentType(str, enum.Enum):
    """Verified hiring incidents that can trigger a scoring rule."""

    INTERVIEW_FEEDBACK_ON_TIME = "interview_feedback_on_time"
    INTERVIEW_FEEDBACK_LATE = "interview_feedback_late"
    STATUS_UPDATE_ON_TIME = "status_update_on_time"
    STATUS_UPDATE_OVERDUE = "status_update_overdue"
    CANDIDATE_ATTENDED_INTERVIEW = "candidate_attended_interview"
    CANDIDATE_VERIFIED_NO_SHOW = "candidate_verified_no_show"
    INTERVIEWER_LAST_MINUTE_CANCEL = "interviewer_last_minute_cancel"
    CANDIDATE_LAST_MINUTE_RESCHEDULE = "candidate_last_minute_reschedule"


class AppealStatus(str, enum.Enum):
    """Lifecycle status of an accountability dispute/appeal."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ScoringRule(Base):
    """Configurable points rule for a verified hiring incident."""

    __tablename__ = "scoring_rules"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    subject_group: Mapped[SubjectGroup] = mapped_column(
        Enum(SubjectGroup, name="subject_group", native_enum=False),
        nullable=False,
        index=True,
    )
    incident_type: Mapped[IncidentType] = mapped_column(
        Enum(IncidentType, name="incident_type", native_enum=False),
        nullable=False,
        index=True,
    )
    points_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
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


class AccountabilityEntry(Base):
    """Immutable, evidence-backed score ledger entry with duplicate-incident protection."""

    __tablename__ = "accountability_entries"
    __table_args__ = (
        UniqueConstraint(
            "subject_group",
            "subject_id",
            "rule_id",
            "incident_key",
            name="uq_accountability_incident",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("scoring_rules.id"), index=True, nullable=False
    )
    subject_group: Mapped[SubjectGroup] = mapped_column(
        Enum(SubjectGroup, name="subject_group", native_enum=False),
        nullable=False,
        index=True,
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True, nullable=False)
    incident_key: Mapped[str] = mapped_column(String(255), nullable=False)
    points_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence: Mapped[dict] = mapped_column(_JSONType, nullable=False)
    source_event_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("ingested_events.id"), nullable=True
    )
    sla_timer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("sla_timers.id"), nullable=True
    )
    is_reversed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True, nullable=False
    )


class AccountabilityAppeal(Base):
    """Dispute or exception request filed against an accountability entry."""

    __tablename__ = "accountability_appeals"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("accountability_entries.id"), index=True, nullable=False
    )
    submitted_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_evidence: Mapped[dict] = mapped_column(_JSONType, default=dict, nullable=False)
    status: Mapped[AppealStatus] = mapped_column(
        Enum(AppealStatus, name="appeal_status", native_enum=False),
        default=AppealStatus.PENDING,
        nullable=False,
        index=True,
    )
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("stakeholders.id"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
