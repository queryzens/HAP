"""Pydantic schemas for internal stakeholders."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.identity.models import StakeholderRole


class StakeholderCreate(BaseModel):
    """Payload to register an internal stakeholder."""

    external_id: str | None = Field(default=None, max_length=255)
    email: str = Field(..., max_length=320)
    full_name: str = Field(..., min_length=1, max_length=255)
    role: StakeholderRole
    timezone: str = Field(default="UTC", max_length=64)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class StakeholderUpdate(BaseModel):
    """Payload to update a stakeholder's role, active status, or password."""

    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    role: StakeholderRole | None = None
    timezone: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., max_length=320)
    password: str = Field(..., min_length=1, max_length=128)


class BootstrapAdminRequest(BaseModel):
    email: str = Field(..., max_length=320)
    full_name: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    timezone: str = Field(default="UTC", max_length=64)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    stakeholder: "StakeholderRead"


class StakeholderRead(BaseModel):
    """Public representation of a stakeholder."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    external_id: str | None
    email: str
    full_name: str
    role: StakeholderRole
    timezone: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
