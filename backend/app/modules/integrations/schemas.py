"""Pydantic schemas for integration configurations and webhook results."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.integrations.models import IntegrationProvider


class IntegrationConfigCreate(BaseModel):
    provider: IntegrationProvider
    name: str = Field(..., min_length=1, max_length=255)
    is_active: bool = True
    webhook_secret: str | None = Field(default=None, max_length=255)
    config: dict = Field(default_factory=dict)


class IntegrationConfigUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    is_active: bool | None = None
    webhook_secret: str | None = Field(default=None, max_length=255)
    config: dict | None = None


class IntegrationConfigRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: IntegrationProvider
    name: str
    is_active: bool
    has_webhook_secret: bool = False
    config: dict
    last_synced_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_safe(cls, obj) -> "IntegrationConfigRead":
        return cls(
            id=obj.id,
            provider=obj.provider,
            name=obj.name,
            is_active=obj.is_active,
            has_webhook_secret=bool(obj.webhook_secret),
            config=obj.config,
            last_synced_at=obj.last_synced_at,
            created_at=obj.created_at,
            updated_at=obj.updated_at,
        )


class WebhookIngestResult(BaseModel):
    provider: IntegrationProvider
    events_received: int
    events_created: int
    events_duplicate: int
