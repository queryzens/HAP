"""Reports API router providing evidence-based hiring accountability metrics."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.accountability.models import AccountabilityAppeal, AppealStatus
from app.modules.hiring.models import (
    Application,
    ApplicationStatus,
    Requisition,
    RequisitionStatus,
)
from app.modules.notifications.models import NotificationLog, NotificationStatus
from app.modules.sla.models import SLATimer, SLATimerStatus

router = APIRouter(prefix="/reports", tags=["reports"])


class RequisitionBottleneck(BaseModel):
    requisition_id: str
    title: str
    active_applications: int
    breached_slas: int


class OverviewReport(BaseModel):
    active_requisitions: int
    active_applications: int
    active_sla_timers: int
    breached_sla_timers: int
    completed_sla_timers: int
    sla_compliance_rate: float
    notifications_attempted: int
    notifications_delivered: int
    notifications_replied: int
    pending_appeals: int
    requisition_bottlenecks: list[RequisitionBottleneck]


@router.get("/overview", response_model=OverviewReport)
def get_overview_report(db: Session = Depends(get_db)) -> OverviewReport:
    """Compute overall SLA compliance, communication metrics, and requisition bottlenecks."""
    active_reqs = (
        db.execute(
            select(func.count(Requisition.id)).where(Requisition.status == RequisitionStatus.OPEN)
        ).scalar()
        or 0
    )
    active_apps = (
        db.execute(
            select(func.count(Application.id)).where(Application.status == ApplicationStatus.ACTIVE)
        ).scalar()
        or 0
    )
    active_timers = (
        db.execute(
            select(func.count(SLATimer.id)).where(SLATimer.status == SLATimerStatus.ACTIVE)
        ).scalar()
        or 0
    )
    breached_timers = (
        db.execute(
            select(func.count(SLATimer.id)).where(SLATimer.status == SLATimerStatus.BREACHED)
        ).scalar()
        or 0
    )
    completed_timers = (
        db.execute(
            select(func.count(SLATimer.id)).where(SLATimer.status == SLATimerStatus.COMPLETED)
        ).scalar()
        or 0
    )
    total_finished = completed_timers + breached_timers
    compliance_rate = (
        round((completed_timers / total_finished) * 100.0, 1) if total_finished > 0 else 100.0
    )

    notif_attempted = (
        db.execute(
            select(func.count(NotificationLog.id)).where(NotificationLog.attempted_at.is_not(None))
        ).scalar()
        or 0
    )
    notif_delivered = (
        db.execute(
            select(func.count(NotificationLog.id)).where(NotificationLog.delivered_at.is_not(None))
        ).scalar()
        or 0
    )
    notif_replied = (
        db.execute(
            select(func.count(NotificationLog.id)).where(
                NotificationLog.status == NotificationStatus.REPLIED
            )
        ).scalar()
        or 0
    )
    pending_appeals = (
        db.execute(
            select(func.count(AccountabilityAppeal.id)).where(
                AccountabilityAppeal.status == AppealStatus.PENDING
            )
        ).scalar()
        or 0
    )

    open_reqs = list(
        db.execute(select(Requisition).where(Requisition.status == RequisitionStatus.OPEN))
        .scalars()
        .all()
    )
    bottlenecks: list[RequisitionBottleneck] = []
    for req in open_reqs:
        req_apps = list(
            db.execute(
                select(Application.id).where(
                    Application.requisition_id == req.id,
                    Application.status == ApplicationStatus.ACTIVE,
                )
            )
            .scalars()
            .all()
        )
        req_breaches = (
            db.execute(
                select(func.count(SLATimer.id)).where(
                    SLATimer.entity_id.in_(req_apps),
                    SLATimer.status == SLATimerStatus.BREACHED,
                )
            ).scalar()
            or 0
            if req_apps
            else 0
        )
        bottlenecks.append(
            RequisitionBottleneck(
                requisition_id=str(req.id),
                title=req.title,
                active_applications=len(req_apps),
                breached_slas=req_breaches,
            )
        )

    return OverviewReport(
        active_requisitions=active_reqs,
        active_applications=active_apps,
        active_sla_timers=active_timers,
        breached_sla_timers=breached_timers,
        completed_sla_timers=completed_timers,
        sla_compliance_rate=compliance_rate,
        notifications_attempted=notif_attempted,
        notifications_delivered=notif_delivered,
        notifications_replied=notif_replied,
        pending_appeals=pending_appeals,
        requisition_bottlenecks=bottlenecks,
    )
