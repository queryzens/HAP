"""Pydantic schemas for notifications."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.modules.notifications.models import NotificationStatus, RecipientType


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    recipient_type: RecipientType
    recipient_id: uuid.UUID
    recipient_email: str
    channel: str
    template_key: str
    subject: str
    body: str
    status: NotificationStatus
    entity_type: str | None
    entity_id: uuid.UUID | None
    sla_timer_id: uuid.UUID | None
    provider_message_id: str | None
    error_message: str | None
    attempted_at: datetime | None
    delivered_at: datetime | None
    replied_at: datetime | None
    created_at: datetime


class SweepResult(BaseModel):
    breached_count: int
    reminded_count: int
    notifications_attempted: int
