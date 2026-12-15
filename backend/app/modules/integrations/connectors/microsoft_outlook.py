"""Microsoft Outlook / Graph Calendar webhook connector."""

from __future__ import annotations

import hmac
import json
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.modules.events.schemas import CanonicalEventType, EventCreate
from app.modules.integrations.connectors.base import BaseConnector, lookup_application_id

_CHANGE_MAP: dict[str, CanonicalEventType] = {
    "created": CanonicalEventType.INTERVIEW_SCHEDULED,
    "updated": CanonicalEventType.INTERVIEW_RESCHEDULED,
    "deleted": CanonicalEventType.INTERVIEW_CANCELLED,
}


class MicrosoftOutlookConnector(BaseConnector):
    """Connector for Microsoft Graph calendar change notifications."""

    provider_name = "microsoft_outlook"

    def verify_webhook(self, headers: dict[str, str], raw_body: bytes, secret: str) -> bool:
        try:
            data = json.loads(raw_body.decode("utf-8"))
        except Exception:
            return False
        notifications = data.get("value", [])
        if not notifications:
            return False
        return all(
            hmac.compare_digest(str(item.get("clientState", "")), secret) for item in notifications
        )

    def parse_webhook(
        self,
        db: Session,
        headers: dict[str, str],
        payload: dict,
    ) -> list[EventCreate]:
        events: list[EventCreate] = []
        for item in payload.get("value", []):
            change_type = str(item.get("changeType", "")).lower()
            event_type = _CHANGE_MAP.get(change_type)
            if not event_type:
                continue
            resource_data = item.get("resourceData", {})
            resource_id = str(resource_data.get("id") or item.get("resource") or "")
            if not resource_id:
                continue
            events.append(
                EventCreate(
                    external_event_id=f"outlook-{resource_id}-{change_type}",
                    source_system=self.provider_name,
                    event_type=event_type,
                    occurred_at=datetime.now(UTC),
                    application_id=lookup_application_id(
                        db, resource_data.get("application_external_id")
                    ),
                    payload={
                        "interview_external_id": resource_id,
                        "scheduled_start": resource_data.get("start"),
                        "scheduled_end": resource_data.get("end"),
                    },
                )
            )
        return events
