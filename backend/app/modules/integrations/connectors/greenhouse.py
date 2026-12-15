"""Greenhouse ATS webhook connector."""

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

_ACTION_MAP: dict[str, CanonicalEventType] = {
    "new_candidate_application": CanonicalEventType.CANDIDATE_APPLIED,
    "candidate_stage_change": CanonicalEventType.APPLICATION_STAGE_CHANGED,
    "offer_created": CanonicalEventType.OFFER_RELEASED,
    "hired_candidate": CanonicalEventType.OFFER_ACCEPTED,
    "rejected_candidate": CanonicalEventType.OFFER_REJECTED,
}


class GreenhouseConnector(BaseConnector):
    """Connector for Greenhouse webhook events (Signature: sha256 <hex>)."""

    provider_name = "greenhouse"

    def verify_webhook(self, headers: dict[str, str], raw_body: bytes, secret: str) -> bool:
        signature_header = headers.get("signature") or headers.get("Signature") or ""
        if not signature_header:
            return False
        parts = signature_header.split(" ", 1)
        provided_hex = parts[1] if len(parts) == 2 and parts[0].lower() == "sha256" else parts[0]
        expected_hex = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(provided_hex.lower(), expected_hex.lower())

    def parse_webhook(
        self,
        db: Session,
        headers: dict[str, str],
        payload: dict,
    ) -> list[EventCreate]:
        action = payload.get("action", "")
        event_type = _ACTION_MAP.get(action)
        if not event_type:
            return []

        body_payload = payload.get("payload", {})
        app_data = body_payload.get("application", {})
        cand_data = app_data.get("candidate", {}) or body_payload.get("candidate", {})
        jobs = app_data.get("jobs", [])
        job_id = (
            str(jobs[0]["id"]) if jobs and isinstance(jobs[0], dict) and "id" in jobs[0] else None
        )

        external_app_id = str(app_data["id"]) if "id" in app_data else None
        external_cand_id = str(cand_data["id"]) if "id" in cand_data else None

        event_id = str(
            payload.get("event_id")
            or headers.get("greenhouse-event-id")
            or f"gh-{action}-{external_app_id or 'unknown'}"
        )
        stage_name = None
        if isinstance(app_data.get("current_stage"), dict):
            stage_name = app_data["current_stage"].get("name")

        return [
            EventCreate(
                external_event_id=event_id,
                source_system=self.provider_name,
                event_type=event_type,
                occurred_at=datetime.now(UTC),
                candidate_id=lookup_candidate_id(db, external_cand_id),
                requisition_id=lookup_requisition_id(db, job_id),
                application_id=lookup_application_id(db, external_app_id),
                payload={
                    "greenhouse_action": action,
                    "stage": stage_name,
                    "raw_application_id": external_app_id,
                },
            )
        ]
