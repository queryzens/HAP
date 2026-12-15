"""Audit API router (read-only)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.modules.audit.models import AuditLog
from app.modules.audit.schemas import AuditLogRead
from app.modules.identity.models import StakeholderRole

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get(
    "",
    response_model=list[AuditLogRead],
    dependencies=[
        Depends(
            require_roles(
                StakeholderRole.ADMIN,
                StakeholderRole.RECRUITER,
                StakeholderRole.HIRING_MANAGER,
            )
        )
    ],
)
def list_audit_logs(
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    action: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[AuditLog]:
    """List immutable audit log entries with optional filtering."""
    stmt = select(AuditLog).order_by(desc(AuditLog.created_at), desc(AuditLog.id))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    stmt = stmt.limit(limit).offset(offset)
    return list(db.execute(stmt).scalars().all())
