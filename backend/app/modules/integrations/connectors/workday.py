"""Workday Recruiting Business Process webhook connector."""

from __future__ import annotations

import hashlib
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

_BP_EVENT_MAP: dict[str, CanonicalEventType] = {
    "job_application_created": CanonicalEventType.CANDIDATE_APPLIED,
    "stage_changed": CanonicalEventType.APPLICATION_STAGE_CHANGED,
    "interview_scheduled": CanonicalEventType.INTERVIEW_SCHEDULED,
    "offer_extended": CanonicalEventType.OFFER_RELEASED,
    "hire_completed": CanonicalEventType.OFFER_ACCEPTED,
    "candidate_declined": CanonicalEventType.OFFER_REJECTED,
    "requisition_closed": CanonicalEventType.REQUISITION_CLOSED,
}


class WorkdayConnector(BaseConnector):
    """Connector for Workday Business Process Integration Subscriptions (JSON)."""

    provider_name = "workday"

    def verify_webhook(self, headers: dict[str, str], raw_body: bytes, secret: str) -> bool:
        sig = headers.get("x-workday-signature") or headers.get("X-Workday-Signature") or ""
        if sig:
            expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
            return hmac.compare_digest(sig.lower(), expected.lower())

        token = headers.get("x-hap-webhook-token") or headers.get("X-HAP-Webhook-Token") or ""
        if token:
            return hmac.compare_digest(token, secret)
        return False

    def parse_webhook(
        self,
        db: Session,
        headers: dict[str, str],
        payload: dict,
    ) -> list[EventCreate]:
        bp_event = str(
            payload.get("business_process_event") or payload.get("event_type") or ""
        ).lower()
        event_type = _BP_EVENT_MAP.get(bp_event)
        if not event_type:
            return []

        ext_app_id = str(payload["application_id"]) if payload.get("application_id") else None
        ext_cand_id = str(payload["candidate_id"]) if payload.get("candidate_id") else None
        ext_req_id = str(payload["requisition_id"]) if payload.get("requisition_id") else None
        event_id = str(
            payload.get("event_id") or f"wd-{bp_event}-{ext_app_id or ext_req_id or 'unknown'}"
        )

        return [
            EventCreate(
                external_event_id=event_id,
                source_system=self.provider_name,
                event_type=event_type,
                occurred_at=datetime.now(UTC),
                candidate_id=lookup_candidate_id(db, ext_cand_id),
                requisition_id=lookup_requisition_id(db, ext_req_id),
                application_id=lookup_application_id(db, ext_app_id),
                payload={
                    "workday_bp_event": bp_event,
                    "stage": payload.get("stage"),
                    "interview_external_id": payload.get("interview_id"),
                },
            )
        ]
