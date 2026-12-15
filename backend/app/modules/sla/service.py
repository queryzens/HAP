"""SLA service: deadline calculation and timer lifecycle management."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.modules.accountability.models import IncidentType, SubjectGroup
from app.modules.accountability.service import record_incident
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import record_action
from app.modules.hiring.models import Application, Candidate, Requisition
from app.modules.identity.models import Stakeholder
from app.modules.notifications.models import RecipientType
from app.modules.notifications.service import (
    send_neutral_candidate_delay_update,
    send_notification,
)
from app.modules.sla.models import (
    Holiday,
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

    holidays: set[date] = set()
    if policy.business_days_only:
        holidays = set(db.execute(select(Holiday.holiday_date)).scalars().all())

    due_at = calculate_due_at(
        started_at,
        policy.duration_minutes,
        business_days_only=policy.business_days_only,
        holidays=holidays,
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


def sweep_sla_timers(
    db: Session,
    *,
    now: datetime | None = None,
    reminder_window_minutes: int = 240,
) -> dict[str, int]:
    """Process overdue SLA breaches and send upcoming SLA reminders."""
    current = _ensure_utc(now or datetime.now(UTC))
    breached_count = 0
    reminded_count = 0
    notifications_attempted = 0

    active_timers = list(
        db.execute(select(SLATimer).where(SLATimer.status == SLATimerStatus.ACTIVE)).scalars().all()
    )

    for timer in active_timers:
        due_utc = _ensure_utc(timer.due_at)
        policy = db.get(SLAPolicy, timer.policy_id)
        stakeholder = (
            db.get(Stakeholder, timer.responsible_stakeholder_id)
            if timer.responsible_stakeholder_id
            else None
        )

        # 1. Process SLA breach
        if due_utc < current:
            timer.status = SLATimerStatus.BREACHED
            timer.breached_at = current
            breached_count += 1

            record_action(
                db,
                actor_type=AuditActorType.SYSTEM,
                actor_id=None,
                action="sla.timer_breached",
                entity_type="sla_timer",
                entity_id=timer.id,
                evidence={
                    "due_at": due_utc.isoformat(),
                    "breached_at": current.isoformat(),
                    "activity_type": policy.activity_type.value if policy else None,
                },
            )

            # Trigger accountability rule if applicable (deduplicated by sla_timer_id)
            if stakeholder and policy:
                if policy.activity_type == SLAActivityType.INTERVIEW_FEEDBACK:
                    record_incident(
                        db,
                        subject_group=SubjectGroup.INTERVIEWER,
                        subject_id=stakeholder.id,
                        incident_type=IncidentType.INTERVIEW_FEEDBACK_LATE,
                        incident_key=f"sla_timer:{timer.id}",
                        evidence={"sla_timer_id": str(timer.id), "due_at": due_utc.isoformat()},
                        sla_timer_id=timer.id,
                    )
                elif policy.activity_type == SLAActivityType.CANDIDATE_STATUS_UPDATE:
                    record_incident(
                        db,
                        subject_group=SubjectGroup.RECRUITER,
                        subject_id=stakeholder.id,
                        incident_type=IncidentType.STATUS_UPDATE_OVERDUE,
                        incident_key=f"sla_timer:{timer.id}",
                        evidence={"sla_timer_id": str(timer.id), "due_at": due_utc.isoformat()},
                        sla_timer_id=timer.id,
                    )

            # Notify responsible stakeholder of breach
            if stakeholder:
                send_notification(
                    db,
                    recipient_type=RecipientType.STAKEHOLDER,
                    recipient_id=stakeholder.id,
                    recipient_email=stakeholder.email,
                    template_key="sla_breach_escalation",
                    subject=f"SLA Breach: {policy.name if policy else 'Action Required'}",
                    body=(
                        f"Hi {stakeholder.full_name},\n\n"
                        f"An SLA deadline ({policy.name if policy else timer.id}) "
                        f"was breached at {current.isoformat()}. Please take action promptly.\n"
                    ),
                    entity_type=timer.entity_type.value,
                    entity_id=timer.entity_id,
                    sla_timer_id=timer.id,
                )
                notifications_attempted += 1

            # Send neutral delay update to candidate if status update is overdue
            if (
                policy
                and policy.activity_type == SLAActivityType.CANDIDATE_STATUS_UPDATE
                and timer.entity_type == SLAEntityType.APPLICATION
            ):
                app_record = db.get(Application, timer.entity_id)
                if app_record:
                    candidate = db.get(Candidate, app_record.candidate_id)
                    req = db.get(Requisition, app_record.requisition_id)
                    if candidate and candidate.email:
                        send_neutral_candidate_delay_update(
                            db,
                            candidate_id=candidate.id,
                            candidate_email=candidate.email,
                            candidate_name=candidate.full_name,
                            requisition_title=req.title if req else "the open role",
                            application_id=app_record.id,
                            sla_timer_id=timer.id,
                        )
                        notifications_attempted += 1

        # 2. Process upcoming reminder
        elif timer.reminder_sent_at is None and due_utc <= current + timedelta(
            minutes=reminder_window_minutes
        ):
            timer.reminder_sent_at = current
            reminded_count += 1
            if stakeholder:
                send_notification(
                    db,
                    recipient_type=RecipientType.STAKEHOLDER,
                    recipient_id=stakeholder.id,
                    recipient_email=stakeholder.email,
                    template_key="sla_upcoming_reminder",
                    subject=f"Reminder: {policy.name if policy else 'SLA'} due soon",
                    body=(
                        f"Hi {stakeholder.full_name},\n\n"
                        f"Your pending action ({policy.name if policy else timer.id}) "
                        f"is due at {due_utc.isoformat()}.\n"
                    ),
                    entity_type=timer.entity_type.value,
                    entity_id=timer.entity_id,
                    sla_timer_id=timer.id,
                )
                notifications_attempted += 1

    return {
        "breached_count": breached_count,
        "reminded_count": reminded_count,
        "notifications_attempted": notifications_attempted,
    }
