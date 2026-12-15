"""Notification service: dispatch, neutral templates, and delivery/reply tracking."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import record_action
from app.modules.notifications.email_provider import EmailProvider, get_email_provider
from app.modules.notifications.models import NotificationLog, NotificationStatus, RecipientType


def send_notification(
    db: Session,
    *,
    recipient_type: RecipientType,
    recipient_id: uuid.UUID,
    recipient_email: str,
    template_key: str,
    subject: str,
    body: str,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    sla_timer_id: uuid.UUID | None = None,
    provider: EmailProvider | None = None,
) -> NotificationLog:
    """Persist and attempt to send an email notification without assuming delivery/read."""
    now = datetime.now(UTC)
    log = NotificationLog(
        recipient_type=recipient_type,
        recipient_id=recipient_id,
        recipient_email=recipient_email,
        channel="email",
        template_key=template_key,
        subject=subject,
        body=body,
        status=NotificationStatus.PENDING,
        entity_type=entity_type,
        entity_id=entity_id,
        sla_timer_id=sla_timer_id,
    )
    db.add(log)
    db.flush()

    email_provider = provider or get_email_provider()
    log.attempted_at = now
    try:
        msg_id = email_provider.send(to_email=recipient_email, subject=subject, body=body)
        log.provider_message_id = msg_id
        log.status = NotificationStatus.ATTEMPTED
        audit_action = "notification.attempted"
        evidence = {"template_key": template_key, "provider_message_id": msg_id}
    except Exception as exc:
        log.status = NotificationStatus.FAILED
        log.error_message = str(exc)
        audit_action = "notification.failed"
        evidence = {"template_key": template_key, "error": str(exc)}

    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action=audit_action,
        entity_type="notification_log",
        entity_id=log.id,
        evidence=evidence,
    )
    return log


def send_neutral_candidate_delay_update(
    db: Session,
    *,
    candidate_id: uuid.UUID,
    candidate_email: str,
    candidate_name: str,
    requisition_title: str,
    application_id: uuid.UUID,
    sla_timer_id: uuid.UUID | None = None,
) -> NotificationLog:
    """Send a neutral delay update when no hiring decision is recorded (never a false outcome)."""
    subject = f"Update on your application for {requisition_title}"
    body = (
        f"Hi {candidate_name},\n\n"
        f"Thank you for your patience regarding your application for {requisition_title}. "
        "Your application is still under review, and our team needs a little more time "
        "before sharing an update. We appreciate your time and will follow up as soon as "
        "the next step is confirmed.\n"
    )
    return send_notification(
        db,
        recipient_type=RecipientType.CANDIDATE,
        recipient_id=candidate_id,
        recipient_email=candidate_email,
        template_key="neutral_delay_update",
        subject=subject,
        body=body,
        entity_type="application",
        entity_id=application_id,
        sla_timer_id=sla_timer_id,
    )


def mark_notification_delivered(
    db: Session, notification_id: uuid.UUID, delivered_at: datetime | None = None
) -> NotificationLog:
    """Record provider-confirmed delivery status."""
    log = db.get(NotificationLog, notification_id)
    if not log:
        raise NotFoundError("Notification log not found.")
    now = delivered_at or datetime.now(UTC)
    log.delivered_at = now
    if log.status != NotificationStatus.REPLIED:
        log.status = NotificationStatus.DELIVERED
    record_action(
        db,
        actor_type=AuditActorType.INTEGRATION,
        actor_id="email_provider",
        action="notification.delivered",
        entity_type="notification_log",
        entity_id=log.id,
        evidence={"delivered_at": now.isoformat()},
    )
    return log


def mark_notification_replied(
    db: Session, notification_id: uuid.UUID, replied_at: datetime | None = None
) -> NotificationLog:
    """Record provider-confirmed reply status."""
    log = db.get(NotificationLog, notification_id)
    if not log:
        raise NotFoundError("Notification log not found.")
    now = replied_at or datetime.now(UTC)
    log.replied_at = now
    log.delivered_at = log.delivered_at or now
    log.status = NotificationStatus.REPLIED
    record_action(
        db,
        actor_type=AuditActorType.INTEGRATION,
        actor_id="email_provider",
        action="notification.replied",
        entity_type="notification_log",
        entity_id=log.id,
        evidence={"replied_at": now.isoformat()},
    )
    return log
