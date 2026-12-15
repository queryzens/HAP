"""Accountability API router for scoring rules, score summaries, and appeals."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import require_roles
from app.modules.accountability.models import (
    AccountabilityAppeal,
    AccountabilityEntry,
    AppealStatus,
    ScoringRule,
    SubjectGroup,
)
from app.modules.accountability.schemas import (
    AccountabilityEntryRead,
    AppealCreate,
    AppealRead,
    AppealResolve,
    ScoringRuleCreate,
    ScoringRuleRead,
    ScoringRuleUpdate,
    SubjectScoreSummary,
)
from app.modules.accountability.service import (
    get_subject_score_summary,
    resolve_appeal,
    submit_appeal,
)
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import record_action
from app.modules.identity.models import StakeholderRole

router = APIRouter(prefix="/accountability", tags=["accountability"])


@router.post(
    "/rules",
    response_model=ScoringRuleRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(StakeholderRole.ADMIN))],
)
def create_scoring_rule(payload: ScoringRuleCreate, db: Session = Depends(get_db)) -> ScoringRule:
    existing = db.execute(
        select(ScoringRule).where(ScoringRule.name == payload.name)
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Scoring rule '{payload.name}' already exists.")

    rule = ScoringRule(**payload.model_dump())
    db.add(rule)
    db.flush()
    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="accountability.rule_created",
        entity_type="scoring_rule",
        entity_id=rule.id,
        evidence={
            "name": rule.name,
            "subject_group": rule.subject_group.value,
            "incident_type": rule.incident_type.value,
            "points_delta": rule.points_delta,
        },
    )
    db.commit()
    db.refresh(rule)
    return rule


@router.get("/rules", response_model=list[ScoringRuleRead])
def list_scoring_rules(
    subject_group: SubjectGroup | None = None,
    db: Session = Depends(get_db),
) -> list[ScoringRule]:
    stmt = select(ScoringRule).order_by(ScoringRule.name)
    if subject_group:
        stmt = stmt.where(ScoringRule.subject_group == subject_group)
    return list(db.execute(stmt).scalars().all())


@router.patch(
    "/rules/{rule_id}",
    response_model=ScoringRuleRead,
    dependencies=[Depends(require_roles(StakeholderRole.ADMIN))],
)
def update_scoring_rule(
    rule_id: uuid.UUID,
    payload: ScoringRuleUpdate,
    db: Session = Depends(get_db),
) -> ScoringRule:
    rule = db.get(ScoringRule, rule_id)
    if not rule:
        raise NotFoundError("Scoring rule not found.")
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(rule, field, value)
    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="accountability.rule_updated",
        entity_type="scoring_rule",
        entity_id=rule.id,
        evidence=updates,
    )
    db.commit()
    db.refresh(rule)
    return rule


@router.get("/scores/{subject_group}/{subject_id}", response_model=SubjectScoreSummary)
def get_subject_score(
    subject_group: SubjectGroup,
    subject_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> SubjectScoreSummary:
    return get_subject_score_summary(db, subject_group=subject_group, subject_id=subject_id)


@router.get("/entries", response_model=list[AccountabilityEntryRead])
def list_accountability_entries(
    subject_group: SubjectGroup | None = None,
    subject_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
) -> list[AccountabilityEntry]:
    stmt = select(AccountabilityEntry).order_by(desc(AccountabilityEntry.created_at))
    if subject_group:
        stmt = stmt.where(AccountabilityEntry.subject_group == subject_group)
    if subject_id:
        stmt = stmt.where(AccountabilityEntry.subject_id == subject_id)
    return list(db.execute(stmt).scalars().all())


@router.post("/appeals", response_model=AppealRead, status_code=status.HTTP_201_CREATED)
def create_appeal(payload: AppealCreate, db: Session = Depends(get_db)) -> AccountabilityAppeal:
    appeal = submit_appeal(db, payload)
    db.commit()
    db.refresh(appeal)
    return appeal


@router.get("/appeals", response_model=list[AppealRead])
def list_appeals(
    status_filter: AppealStatus | None = None,
    db: Session = Depends(get_db),
) -> list[AccountabilityAppeal]:
    stmt = select(AccountabilityAppeal).order_by(desc(AccountabilityAppeal.created_at))
    if status_filter:
        stmt = stmt.where(AccountabilityAppeal.status == status_filter)
    return list(db.execute(stmt).scalars().all())


@router.post(
    "/appeals/{appeal_id}/resolve",
    response_model=AppealRead,
    dependencies=[Depends(require_roles(StakeholderRole.ADMIN))],
)
def resolve_accountability_appeal(
    appeal_id: uuid.UUID,
    payload: AppealResolve,
    db: Session = Depends(get_db),
) -> AccountabilityAppeal:
    appeal = resolve_appeal(db, appeal_id, payload)
    db.commit()
    db.refresh(appeal)
    return appeal
