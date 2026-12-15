"""Audit service: append-only hash-chained audit logging."""

import hashlib
import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditActorType, AuditLog


def _compute_entry_hash(
    previous_hash: str | None,
    actor_type: AuditActorType,
    actor_id: str | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    evidence: dict,
    created_at: datetime,
) -> str:
    payload = {
        "previous_hash": previous_hash,
        "actor_type": actor_type.value,
        "actor_id": actor_id,
        "action": action,
        "entity_type": entity_type,
        "entity_id": str(entity_id),
        "evidence": evidence,
        "created_at": created_at.isoformat(),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def record_action(
    db: Session,
    *,
    actor_type: AuditActorType,
    actor_id: str | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    evidence: dict,
) -> AuditLog:
    """Append a hash-chained audit entry to the current transaction."""
    latest = db.execute(
        select(AuditLog.entry_hash).order_by(desc(AuditLog.created_at), desc(AuditLog.id)).limit(1)
    ).scalar_one_or_none()

    created_at = datetime.now(UTC)
    entry_hash = _compute_entry_hash(
        previous_hash=latest,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        evidence=evidence,
        created_at=created_at,
    )
    entry = AuditLog(
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        evidence=evidence,
        previous_hash=latest,
        entry_hash=entry_hash,
        created_at=created_at,
    )
    db.add(entry)
    db.flush()
    return entry
