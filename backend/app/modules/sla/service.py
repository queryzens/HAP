"""SLA service: deadline calculation and timer lifecycle management."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import record_action
from app.modules.sla.models import (
    SLAActivityType,
    SLAEntityType,
    SLAPolicy,
    SLATimer,
    SLATimerStatus,
)


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g., from SQLite) to UTC."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def calculate_due_at(
    started_at: datetime,
    duration_minutes: int,
    *,
    business_days_only: bool,
    holidays: set[date] | None = None,
) -> datetime:
    """Calculate the UTC deadline from started_at, optionally skipping weekends and holidays."""
    current = started_at.astimezone(UTC)
    if not business_days_only:
        return current + timedelta(minutes=duration_minutes)

    holiday_dates = holidays or set()
    remaining_minutes = duration_minutes

    while remaining_minutes > 0:
        # Advance in 1-day chunks when >= 1440 minutes remain, or remaining minutes at the end.
        is_non_working = current.weekday() >= 5 or current.date() in holiday_dates
        if is_non_working:
            next_day = (current + timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            current = next_day
            continue

        end_of_day = (current + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        minutes_left_today = int((end_of_day - current).total_seconds() // 60)
        if minutes_left_today <= 0:
            current = end_of_day
            continue

        if remaining_minutes <= minutes_left_today:
            current = current + timedelta(minutes=remaining_minutes)
            remaining_minutes = 0
        else:
            remaining_minutes -= minutes_left_today
            current = end_of_day

    return current


def start_timer_for_activity(
    db: Session,
    *,
    activity_type: SLAActivityType,
    entity_type: SLAEntityType,
    entity_id: uuid.UUID,
    responsible_stakeholder_id: uuid.UUID | None,
    started_at: datetime,
) -> SLATimer | None:
    """Start an SLA timer if an active policy exists for the given activity_type."""
    policy = db.execute(
        select(SLAPolicy)
        .where(SLAPolicy.activity_type == activity_type, SLAPolicy.is_active.is_(True))
        .limit(1)
    ).scalar_one_or_none()
    if not policy:
        return None

    due_at = calculate_due_at(
        started_at,
        policy.duration_minutes,
        business_days_only=policy.business_days_only,
    )
    timer = SLATimer(
        policy_id=policy.id,
        entity_type=entity_type,
        entity_id=entity_id,
        responsible_stakeholder_id=responsible_stakeholder_id,
        status=SLATimerStatus.ACTIVE,
        started_at=started_at,
        due_at=due_at,
    )
    db.add(timer)
    db.flush()

    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="sla.timer_started",
        entity_type="sla_timer",
        entity_id=timer.id,
        evidence={
            "policy_id": str(policy.id),
            "activity_type": activity_type.value,
            "target_entity_type": entity_type.value,
            "target_entity_id": str(entity_id),
            "due_at": due_at.isoformat(),
        },
    )
    return timer


def complete_timers_for_entity(
    db: Session,
    *,
    entity_type: SLAEntityType,
    entity_id: uuid.UUID,
    completed_at: datetime,
) -> list[SLATimer]:
    """Mark all active or paused timers for an entity as completed (or breached if past due)."""
    timers = list(
        db.execute(
            select(SLATimer).where(
                SLATimer.entity_type == entity_type,
                SLATimer.entity_id == entity_id,
                SLATimer.status.in_([SLATimerStatus.ACTIVE, SLATimerStatus.PAUSED]),
            )
        )
        .scalars()
        .all()
    )
    completed_utc = _ensure_utc(completed_at)
    for timer in timers:
        if completed_utc > _ensure_utc(timer.due_at):
            timer.status = SLATimerStatus.BREACHED
            timer.breached_at = timer.breached_at or completed_utc
        else:
            timer.status = SLATimerStatus.COMPLETED
        timer.completed_at = completed_utc
        record_action(
            db,
            actor_type=AuditActorType.SYSTEM,
            actor_id=None,
            action=f"sla.timer_{timer.status.value}",
            entity_type="sla_timer",
            entity_id=timer.id,
            evidence={"completed_at": completed_utc.isoformat()},
        )
    return timers


def pause_timer(db: Session, timer_id: uuid.UUID, paused_at: datetime | None = None) -> SLATimer:
    """Pause an active SLA timer (e.g., when waiting on a candidate response)."""
    timer = db.get(SLATimer, timer_id)
    if not timer:
        raise NotFoundError("SLA timer not found.")
    if timer.status != SLATimerStatus.ACTIVE:
        raise ConflictError(f"Cannot pause SLA timer in status '{timer.status.value}'.")

    now = paused_at or datetime.now(UTC)
    timer.status = SLATimerStatus.PAUSED
    timer.paused_at = now
    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="sla.timer_paused",
        entity_type="sla_timer",
        entity_id=timer.id,
        evidence={"paused_at": now.isoformat()},
    )
    return timer


def resume_timer(db: Session, timer_id: uuid.UUID, resumed_at: datetime | None = None) -> SLATimer:
    """Resume a paused SLA timer and shift due_at forward by the paused duration."""
    timer = db.get(SLATimer, timer_id)
    if not timer:
        raise NotFoundError("SLA timer not found.")
    if timer.status != SLATimerStatus.PAUSED or not timer.paused_at:
        raise ConflictError(f"Cannot resume SLA timer in status '{timer.status.value}'.")

    now = _ensure_utc(resumed_at or datetime.now(UTC))
    paused_at = _ensure_utc(timer.paused_at)
    paused_seconds = max(0, int((now - paused_at).total_seconds()))
    timer.accumulated_pause_seconds += paused_seconds
    timer.due_at = _ensure_utc(timer.due_at) + timedelta(seconds=paused_seconds)
    timer.paused_at = None
    timer.status = SLATimerStatus.ACTIVE

    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="sla.timer_resumed",
        entity_type="sla_timer",
        entity_id=timer.id,
        evidence={
            "resumed_at": now.isoformat(),
            "paused_seconds": paused_seconds,
            "new_due_at": timer.due_at.isoformat(),
        },
    )
    return timer
