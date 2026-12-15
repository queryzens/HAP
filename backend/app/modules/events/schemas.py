"""Pydantic schemas for canonical event ingestion."""

import enum
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.events.models import EventProcessingStatus


class CanonicalEventType(str, enum.Enum):
    """Normalized hiring event types supported by the platform."""

    CANDIDATE_APPLIED = "candidate.applied"
    APPLICATION_STAGE_CHANGED = "application.stage_changed"
    INTERVIEW_SCHEDULED = "interview.scheduled"
    INTERVIEW_RESCHEDULED = "interview.rescheduled"
    INTERVIEW_CANCELLED = "interview.cancelled"
    INTERVIEW_ATTENDANCE_VERIFIED = "interview.attendance_verified"
    INTERVIEW_FEEDBACK_SUBMITTED = "interview.feedback_submitted"
    HIRING_DECISION_RECORDED = "hiring.decision_recorded"
    OFFER_RELEASED = "offer.released"
    OFFER_ACCEPTED = "offer.accepted"
    OFFER_REJECTED = "offer.rejected"
    REQUISITION_PAUSED = "requisition.paused"
    REQUISITION_CLOSED = "requisition.closed"


class EventCreate(BaseModel):
    """Canonical event payload accepted by POST /api/v1/events."""

    external_event_id: str = Field(..., min_length=1, max_length=255)
    source_system: str = Field(..., min_length=1, max_length=100)
    event_type: CanonicalEventType
    occurred_at: datetime
    candidate_id: uuid.UUID | None = None
    requisition_id: uuid.UUID | None = None
    application_id: uuid.UUID | None = None
    actor_stakeholder_id: uuid.UUID | None = None
    payload: dict = Field(default_factory=dict)


class EventRead(BaseModel):
    """Public representation of an ingested event."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    external_event_id: str
    source_system: str
    event_type: str
    occurred_at: datetime
    received_at: datetime
    candidate_id: uuid.UUID | None
    requisition_id: uuid.UUID | None
    application_id: uuid.UUID | None
    actor_stakeholder_id: uuid.UUID | None
    payload: dict
    payload_hash: str
    processing_status: EventProcessingStatus
    error_message: str | None
    retry_count: int


class EventIngestResponse(BaseModel):
    """Response wrapper indicating whether the event was newly created or an idempotent replay."""

    event: EventRead
    duplicate: bool = False
