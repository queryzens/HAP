"""Zoho Recruit ATS webhook connector (Workflow Rules -> Outbound Webhooks)."""

from __future__ import annotations

import hmac
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.modules.events.schemas import CanonicalEventType, EventCreate
from app.modules.integrations.connectors.base import (
    BaseConnector,
    lookup_application_id,
    lookup_candidate_id,
    lookup_requisition_id,
)

_EVENT_MAP: dict[str, CanonicalEventType] = {
    "candidate_applied": CanonicalEventType.CANDIDATE_APPLIED,
    "stage_changed": CanonicalEventType.APPLICATION_STAGE_CHANGED,
    "interview_scheduled": CanonicalEventType.INTERVIEW_SCHEDULED,
    "offer_released": CanonicalEventType.OFFER_RELEASED,
    "offer_accepted": CanonicalEventType.OFFER_ACCEPTED,
    "offer_rejected": CanonicalEventType.OFFER_REJECTED,
    "job_closed": CanonicalEventType.REQUISITION_CLOSED,
}


class ZohoRecruitConnector(BaseConnector):
    """Connector for Zoho Recruit Workflow Rule webhooks."""

    provider_name = "zoho_recruit"

    def verify_webhook(self, headers: dict[str, str], raw_body: bytes, secret: str) -> bool:
        token = (
            headers.get("x-zoho-webhook-token")
            or headers.get("X-Zoho-Webhook-Token")
            or headers.get("x-hap-webhook-token")
            or headers.get("X-HAP-Webhook-Token")
            or ""
        )
        if not token:
            return False
        return hmac.compare_digest(token, secret)

    def parse_webhook(
        self,
        db: Session,
        headers: dict[str, str],
        payload: dict,
    ) -> list[EventCreate]:
        raw_event = str(payload.get("event_type") or payload.get("action") or "").lower()
        event_type = _EVENT_MAP.get(raw_event)
        if not event_type:
            return []

        ext_app_id = str(payload["application_id"]) if payload.get("application_id") else None
        ext_cand_id = str(payload["candidate_id"]) if payload.get("candidate_id") else None
        ext_job_id = str(payload["job_opening_id"]) if payload.get("job_opening_id") else None
        event_id = str(
            payload.get("event_id") or f"zoho-{raw_event}-{ext_app_id or ext_cand_id or 'unknown'}"
        )

        return [
            EventCreate(
                external_event_id=event_id,
                source_system=self.provider_name,
                event_type=event_type,
                occurred_at=datetime.now(UTC),
                candidate_id=lookup_candidate_id(db, ext_cand_id),
                requisition_id=lookup_requisition_id(db, ext_job_id),
                application_id=lookup_application_id(db, ext_app_id),
                payload={
                    "zoho_event": raw_event,
                    "stage": payload.get("stage") or payload.get("candidate_status"),
                    "interview_external_id": payload.get("interview_id"),
                },
            )
        ]
