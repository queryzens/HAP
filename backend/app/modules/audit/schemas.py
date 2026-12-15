"""Pydantic schemas for the audit module."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.modules.audit.models import AuditActorType


class AuditLogRead(BaseModel):
    """Public representation of an immutable audit log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_type: AuditActorType
    actor_id: str | None
    action: str
    entity_type: str
    entity_id: uuid.UUID
    evidence: dict
    previous_hash: str | None
    entry_hash: str
    created_at: datetime
