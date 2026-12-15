"""Google Calendar push notification connector."""

from __future__ import annotations

import hmac
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.modules.events.schemas import CanonicalEventType, EventCreate
from app.modules.integrations.connectors.base import BaseConnector, lookup_application_id


class GoogleCalendarConnector(BaseConnector):
    """Connector for Google Calendar push notifications (X-Goog-Channel-Token)."""

    provider_name = "google_calendar"

    def verify_webhook(self, headers: dict[str, str], raw_body: bytes, secret: str) -> bool:
        token = headers.get("x-goog-channel-token") or headers.get("X-Goog-Channel-Token") or ""
        if not token:
            return False
        return hmac.compare_digest(token, secret)

    def parse_webhook(
        self,
        db: Session,
        headers: dict[str, str],
        payload: dict,
    ) -> list[EventCreate]:
        resource_state = (
            headers.get("x-goog-resource-state") or headers.get("X-Goog-Resource-State") or ""
        ).lower()
        # Initial channel handshake sends 'sync' with no actionable event.
        if resource_state == "sync":
            return []

        event_id = payload.get("id")
        if not event_id:
            return []

        status_str = (payload.get("status") or "confirmed").lower()
        if resource_state == "not_exists" or status_str == "cancelled":
            event_type = CanonicalEventType.INTERVIEW_CANCELLED
        elif payload.get("is_rescheduled"):
            event_type = CanonicalEventType.INTERVIEW_RESCHEDULED
        else:
            event_type = CanonicalEventType.INTERVIEW_SCHEDULED

        ext_app_id = payload.get("application_external_id")
        return [
            EventCreate(
                external_event_id=f"gcal-{event_id}-{event_type.value}",
                source_system=self.provider_name,
                event_type=event_type,
                occurred_at=datetime.now(UTC),
                application_id=lookup_application_id(db, ext_app_id),
                payload={
                    "interview_external_id": str(event_id),
                    "scheduled_start": payload.get("start"),
                    "scheduled_end": payload.get("end"),
                },
            )
        ]
