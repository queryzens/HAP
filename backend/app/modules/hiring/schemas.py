"""Pydantic schemas for hiring entities."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.hiring.models import (
    ApplicationStatus,
    AttendanceStatus,
    AwaitingParty,
    InterviewStatus,
    RequisitionStatus,
)


class CandidateCreate(BaseModel):
    external_id: str = Field(..., min_length=1, max_length=255)
    email: str | None = Field(default=None, max_length=320)
    full_name: str = Field(..., min_length=1, max_length=255)
    timezone: str = Field(default="UTC", max_length=64)


class CandidateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    external_id: str
    email: str | None
    full_name: str
    timezone: str
    created_at: datetime
    updated_at: datetime


class RequisitionCreate(BaseModel):
    external_id: str = Field(..., min_length=1, max_length=255)
    title: str = Field(..., min_length=1, max_length=255)
    department: str | None = Field(default=None, max_length=255)
    hiring_manager_id: uuid.UUID | None = None
    recruiter_id: uuid.UUID | None = None


class RequisitionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    external_id: str
    title: str
    department: str | None
    status: RequisitionStatus
    hiring_manager_id: uuid.UUID | None
    recruiter_id: uuid.UUID | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ApplicationCreate(BaseModel):
    external_id: str = Field(..., min_length=1, max_length=255)
    candidate_id: uuid.UUID
    requisition_id: uuid.UUID
    current_stage: str = Field(default="applied", max_length=255)
    owner_stakeholder_id: uuid.UUID | None = None


class ApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    external_id: str
    candidate_id: uuid.UUID
    requisition_id: uuid.UUID
    current_stage: str
    status: ApplicationStatus
    awaiting_party: AwaitingParty
    owner_stakeholder_id: uuid.UUID | None
    last_activity_at: datetime
    created_at: datetime
    updated_at: datetime


class InterviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    external_id: str
    application_id: uuid.UUID
    scheduled_start: datetime | None
    scheduled_end: datetime | None
    status: InterviewStatus
    attendance_status: AttendanceStatus
    feedback_submitted_at: datetime | None
    interviewer_ids: list[str]
    created_at: datetime
    updated_at: datetime
