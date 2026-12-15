"""Pydantic schemas for SLA policies and timers."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.sla.models import SLAActivityType, SLAEntityType, SLATimerStatus


class SLAPolicyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    activity_type: SLAActivityType
    duration_minutes: int = Field(..., gt=0)
    business_days_only: bool = True
    pause_on_candidate_wait: bool = True
    is_active: bool = True


class SLAPolicyUpdate(BaseModel):
    duration_minutes: int | None = Field(default=None, gt=0)
    business_days_only: bool | None = None
    pause_on_candidate_wait: bool | None = None
    is_active: bool | None = None


class SLAPolicyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    activity_type: SLAActivityType
    duration_minutes: int
    business_days_only: bool
    pause_on_candidate_wait: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SLATimerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    policy_id: uuid.UUID
    entity_type: SLAEntityType
    entity_id: uuid.UUID
    responsible_stakeholder_id: uuid.UUID | None
    status: SLATimerStatus
    started_at: datetime
    paused_at: datetime | None
    accumulated_pause_seconds: int
    due_at: datetime
    completed_at: datetime | None
    breached_at: datetime | None


class HolidayCreate(BaseModel):
    holiday_date: date
    name: str = Field(..., min_length=1, max_length=255)
    region: str = Field(default="global", max_length=64)


class HolidayRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    holiday_date: date
    name: str
    region: str
    created_at: datetime
