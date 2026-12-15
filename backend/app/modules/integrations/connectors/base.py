"""Base connector interface and shared entity lookup helpers."""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.events.schemas import EventCreate
from app.modules.hiring.models import Application, Candidate, Requisition


class BaseConnector(ABC):
    """Abstract base class for all ATS and Calendar connectors."""

    provider_name: str

    @abstractmethod
    def verify_webhook(self, headers: dict[str, str], raw_body: bytes, secret: str) -> bool:
        """Verify webhook authenticity using the provider's signature or token mechanism."""

    @abstractmethod
    def parse_webhook(
        self,
        db: Session,
        headers: dict[str, str],
        payload: dict,
    ) -> list[EventCreate]:
        """Normalize a provider webhook payload into canonical EventCreate objects."""


def lookup_application_id(db: Session, external_id: str | None) -> uuid.UUID | None:
    if not external_id:
        return None
    return db.execute(
        select(Application.id).where(Application.external_id == str(external_id))
    ).scalar_one_or_none()


def lookup_candidate_id(db: Session, external_id: str | None) -> uuid.UUID | None:
    if not external_id:
        return None
    return db.execute(
        select(Candidate.id).where(Candidate.external_id == str(external_id))
    ).scalar_one_or_none()


def lookup_requisition_id(db: Session, external_id: str | None) -> uuid.UUID | None:
    if not external_id:
        return None
    return db.execute(
        select(Requisition.id).where(Requisition.external_id == str(external_id))
    ).scalar_one_or_none()
