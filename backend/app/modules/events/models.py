"""Events module: immutable canonical event log with idempotency."""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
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


class EventProcessingStatus(str, enum.Enum):
    """Processing status for an ingested event."""

    PENDING = "pending"
    PROCESSED = "processed"
    FAILED = "failed"
    IGNORED = "ignored"


class IngestedEvent(Base):
    """Canonical incoming event record."""

    __tablename__ = "ingested_events"
    __table_args__ = (
        UniqueConstraint("source_system", "external_event_id", name="uq_source_external_event"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    external_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    source_system: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    candidate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("candidates.id"), index=True, nullable=True
    )
    requisition_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("requisitions.id"), index=True, nullable=True
    )
    application_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("applications.id"), index=True, nullable=True
    )
    actor_stakeholder_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("stakeholders.id"), nullable=True
    )
    payload: Mapped[dict] = mapped_column(_JSONType, default=dict, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    processing_status: Mapped[EventProcessingStatus] = mapped_column(
        Enum(EventProcessingStatus, name="event_processing_status", native_enum=False),
        default=EventProcessingStatus.PENDING,
        nullable=False,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
