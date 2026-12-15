"""Pydantic schemas for the accountability module."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.accountability.models import AppealStatus, IncidentType, SubjectGroup


class ScoringRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    subject_group: SubjectGroup
    incident_type: IncidentType
    points_delta: int
    description: str | None = None
    is_active: bool = True


class ScoringRuleUpdate(BaseModel):
    points_delta: int | None = None
    description: str | None = None
    is_active: bool | None = None


class ScoringRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    subject_group: SubjectGroup
    incident_type: IncidentType
    points_delta: int
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AccountabilityEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_id: uuid.UUID
    subject_group: SubjectGroup
    subject_id: uuid.UUID
    incident_key: str
    points_delta: int
    evidence: dict
    source_event_id: uuid.UUID | None
    sla_timer_id: uuid.UUID | None
    is_reversed: bool
    reversed_at: datetime | None
    created_at: datetime


class SubjectScoreSummary(BaseModel):
    subject_group: SubjectGroup
    subject_id: uuid.UUID
    total_points: int
    active_entries_count: int
    reversed_entries_count: int
    entries: list[AccountabilityEntryRead]


class AppealCreate(BaseModel):
    entry_id: uuid.UUID
    submitted_by_id: uuid.UUID | None = None
    reason: str = Field(..., min_length=5)
    supporting_evidence: dict = Field(default_factory=dict)


class AppealResolve(BaseModel):
    decision: AppealStatus = Field(..., description="Must be 'approved' or 'rejected'")
    resolution_note: str = Field(..., min_length=1)
    resolved_by_id: uuid.UUID | None = None


class AppealRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    entry_id: uuid.UUID
    submitted_by_id: uuid.UUID | None
    reason: str
    supporting_evidence: dict
    status: AppealStatus
    resolution_note: str | None
    resolved_by_id: uuid.UUID | None
    resolved_at: datetime | None
    created_at: datetime
