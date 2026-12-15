"""SLA API router for managing policies and inspecting/pausing timers."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import require_roles
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import record_action
from app.modules.identity.models import StakeholderRole
from app.modules.notifications.schemas import SweepResult
from app.modules.sla.models import Holiday, SLAPolicy, SLATimer, SLATimerStatus
from app.modules.sla.schemas import (
    HolidayCreate,
    HolidayRead,
    SLAPolicyCreate,
    SLAPolicyRead,
    SLAPolicyUpdate,
    SLATimerRead,
)
from app.modules.sla.service import pause_timer, resume_timer, sweep_sla_timers

router = APIRouter(tags=["sla"])


@router.post(
    "/sla-policies",
    response_model=SLAPolicyRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(StakeholderRole.ADMIN))],
)
def create_sla_policy(payload: SLAPolicyCreate, db: Session = Depends(get_db)) -> SLAPolicy:
    """Create a new SLA policy."""
    existing = db.execute(
        select(SLAPolicy).where(SLAPolicy.name == payload.name)
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"SLA policy '{payload.name}' already exists.")

    policy = SLAPolicy(**payload.model_dump())
    db.add(policy)
    db.flush()
    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="sla.policy_created",
        entity_type="sla_policy",
        entity_id=policy.id,
        evidence={
            "name": policy.name,
            "activity_type": policy.activity_type.value,
            "duration_minutes": policy.duration_minutes,
        },
    )
    db.commit()
    db.refresh(policy)
    return policy


@router.get("/sla-policies", response_model=list[SLAPolicyRead])
def list_sla_policies(db: Session = Depends(get_db)) -> list[SLAPolicy]:
    return list(db.execute(select(SLAPolicy).order_by(SLAPolicy.name)).scalars().all())


@router.patch(
    "/sla-policies/{policy_id}",
    response_model=SLAPolicyRead,
    dependencies=[Depends(require_roles(StakeholderRole.ADMIN))],
)
def update_sla_policy(
    policy_id: uuid.UUID,
    payload: SLAPolicyUpdate,
    db: Session = Depends(get_db),
) -> SLAPolicy:
    policy = db.get(SLAPolicy, policy_id)
    if not policy:
        raise NotFoundError("SLA policy not found.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(policy, field, value)

    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="sla.policy_updated",
        entity_type="sla_policy",
        entity_id=policy.id,
        evidence=updates,
    )
    db.commit()
    db.refresh(policy)
    return policy


@router.get("/sla-timers", response_model=list[SLATimerRead])
def list_sla_timers(
    status_filter: SLATimerStatus | None = None,
    responsible_stakeholder_id: uuid.UUID | None = None,
    overdue: bool = False,
    db: Session = Depends(get_db),
) -> list[SLATimer]:
    stmt = select(SLATimer).order_by(SLATimer.due_at.asc())
    if status_filter:
        stmt = stmt.where(SLATimer.status == status_filter)
    if responsible_stakeholder_id:
        stmt = stmt.where(SLATimer.responsible_stakeholder_id == responsible_stakeholder_id)
    if overdue:
        stmt = stmt.where(
            SLATimer.status == SLATimerStatus.ACTIVE,
            SLATimer.due_at < datetime.now(UTC),
        )
    return list(db.execute(stmt).scalars().all())


@router.post("/sla-timers/{timer_id}/pause", response_model=SLATimerRead)
def pause_sla_timer(timer_id: uuid.UUID, db: Session = Depends(get_db)) -> SLATimer:
    timer = pause_timer(db, timer_id)
    db.commit()
    db.refresh(timer)
    return timer


@router.post("/sla-timers/{timer_id}/resume", response_model=SLATimerRead)
def resume_sla_timer(timer_id: uuid.UUID, db: Session = Depends(get_db)) -> SLATimer:
    timer = resume_timer(db, timer_id)
    db.commit()
    db.refresh(timer)
    return timer


@router.post("/sla-timers/sweep", response_model=SweepResult)
def trigger_sla_sweep(
    reminder_window_minutes: int = 240,
    db: Session = Depends(get_db),
) -> SweepResult:
    """Synchronously sweep overdue SLA breaches and upcoming reminders."""
    result = sweep_sla_timers(db, reminder_window_minutes=reminder_window_minutes)
    db.commit()
    return SweepResult(**result)


@router.post(
    "/holidays",
    response_model=HolidayRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(StakeholderRole.ADMIN))],
)
def create_holiday(payload: HolidayCreate, db: Session = Depends(get_db)) -> Holiday:
    """Register a company or regional holiday (admin only)."""
    existing = db.execute(
        select(Holiday).where(Holiday.holiday_date == payload.holiday_date)
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Holiday on '{payload.holiday_date}' already exists.")
    holiday = Holiday(**payload.model_dump())
    db.add(holiday)
    db.flush()
    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="sla.holiday_created",
        entity_type="holiday",
        entity_id=holiday.id,
        evidence={"holiday_date": holiday.holiday_date.isoformat(), "name": holiday.name},
    )
    db.commit()
    db.refresh(holiday)
    return holiday


@router.get("/holidays", response_model=list[HolidayRead])
def list_holidays(db: Session = Depends(get_db)) -> list[Holiday]:
    return list(db.execute(select(Holiday).order_by(Holiday.holiday_date.asc())).scalars().all())


@router.delete(
    "/holidays/{holiday_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_roles(StakeholderRole.ADMIN))],
)
def delete_holiday(holiday_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    holiday = db.get(Holiday, holiday_id)
    if not holiday:
        raise NotFoundError("Holiday not found.")
    db.delete(holiday)
    db.commit()
