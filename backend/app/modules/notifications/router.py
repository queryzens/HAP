"""Notifications API router."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.notifications.models import NotificationLog, NotificationStatus
from app.modules.notifications.schemas import NotificationRead
from app.modules.notifications.service import (
    mark_notification_delivered,
    mark_notification_replied,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationRead])
def list_notifications(
    status_filter: NotificationStatus | None = None,
    template_key: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[NotificationLog]:
    stmt = select(NotificationLog).order_by(desc(NotificationLog.created_at))
    if status_filter:
        stmt = stmt.where(NotificationLog.status == status_filter)
    if template_key:
        stmt = stmt.where(NotificationLog.template_key == template_key)
    stmt = stmt.limit(limit).offset(offset)
    return list(db.execute(stmt).scalars().all())


@router.post("/{notification_id}/mark-delivered", response_model=NotificationRead)
def webhook_mark_delivered(
    notification_id: uuid.UUID, db: Session = Depends(get_db)
) -> NotificationLog:
    log = mark_notification_delivered(db, notification_id)
    db.commit()
    db.refresh(log)
    return log


@router.post("/{notification_id}/mark-replied", response_model=NotificationRead)
def webhook_mark_replied(
    notification_id: uuid.UUID, db: Session = Depends(get_db)
) -> NotificationLog:
    log = mark_notification_replied(db, notification_id)
    db.commit()
    db.refresh(log)
    return log
