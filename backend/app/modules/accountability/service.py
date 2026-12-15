"""Accountability service: evidence-backed scoring, deduplication, and appeals."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.modules.accountability.models import (
    AccountabilityAppeal,
    AccountabilityEntry,
    AppealStatus,
    IncidentType,
    ScoringRule,
    SubjectGroup,
)
from app.modules.accountability.schemas import AppealCreate, AppealResolve, SubjectScoreSummary
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import record_action


def record_incident(
    db: Session,
    *,
    subject_group: SubjectGroup,
    subject_id: uuid.UUID,
    incident_type: IncidentType,
    incident_key: str,
    evidence: dict,
    source_event_id: uuid.UUID | None = None,
    sla_timer_id: uuid.UUID | None = None,
) -> list[AccountabilityEntry]:
    """Apply active scoring rules for a verified incident without duplicating incidents."""
    if not evidence:
        raise ValidationError("Evidence is required for every accountability score change.")

    rules = list(
        db.execute(
            select(ScoringRule).where(
                ScoringRule.subject_group == subject_group,
                ScoringRule.incident_type == incident_type,
                ScoringRule.is_active.is_(True),
            )
        )
        .scalars()
        .all()
    )

    created_entries: list[AccountabilityEntry] = []
    for rule in rules:
        existing = db.execute(
            select(AccountabilityEntry).where(
                AccountabilityEntry.subject_group == subject_group,
                AccountabilityEntry.subject_id == subject_id,
                AccountabilityEntry.rule_id == rule.id,
                AccountabilityEntry.incident_key == incident_key,
            )
        ).scalar_one_or_none()
        if existing:
            continue

        entry = AccountabilityEntry(
            rule_id=rule.id,
            subject_group=subject_group,
            subject_id=subject_id,
            incident_key=incident_key,
            points_delta=rule.points_delta,
            evidence=evidence,
            source_event_id=source_event_id,
            sla_timer_id=sla_timer_id,
        )
        db.add(entry)
        db.flush()

        record_action(
            db,
            actor_type=AuditActorType.SYSTEM,
            actor_id=None,
            action="accountability.entry_recorded",
            entity_type="accountability_entry",
            entity_id=entry.id,
            evidence={
                "rule_id": str(rule.id),
                "subject_group": subject_group.value,
                "subject_id": str(subject_id),
                "incident_type": incident_type.value,
                "incident_key": incident_key,
                "points_delta": rule.points_delta,
            },
        )
        created_entries.append(entry)

    return created_entries


def get_subject_score_summary(
    db: Session,
    *,
    subject_group: SubjectGroup,
    subject_id: uuid.UUID,
) -> SubjectScoreSummary:
    """Compute a subject's transparent score summary from non-reversed ledger entries."""
    entries = list(
        db.execute(
            select(AccountabilityEntry)
            .where(
                AccountabilityEntry.subject_group == subject_group,
                AccountabilityEntry.subject_id == subject_id,
            )
            .order_by(desc(AccountabilityEntry.created_at))
        )
        .scalars()
        .all()
    )
    active = [e for e in entries if not e.is_reversed]
    reversed_count = len(entries) - len(active)
    total_points = sum(e.points_delta for e in active)

    return SubjectScoreSummary(
        subject_group=subject_group,
        subject_id=subject_id,
        total_points=total_points,
        active_entries_count=len(active),
        reversed_entries_count=reversed_count,
        entries=entries,
    )


def submit_appeal(db: Session, payload: AppealCreate) -> AccountabilityAppeal:
    """Submit a dispute/appeal against an accountability entry."""
    entry = db.get(AccountabilityEntry, payload.entry_id)
    if not entry:
        raise NotFoundError("Accountability entry not found.")
    if entry.is_reversed:
        raise ConflictError("Accountability entry has already been reversed.")

    appeal = AccountabilityAppeal(**payload.model_dump())
    db.add(appeal)
    db.flush()

    record_action(
        db,
        actor_type=AuditActorType.STAKEHOLDER,
        actor_id=str(payload.submitted_by_id) if payload.submitted_by_id else None,
        action="accountability.appeal_submitted",
        entity_type="accountability_appeal",
        entity_id=appeal.id,
        evidence={"entry_id": str(entry.id), "reason": payload.reason},
    )
    return appeal


def resolve_appeal(
    db: Session,
    appeal_id: uuid.UUID,
    payload: AppealResolve,
) -> AccountabilityAppeal:
    """Approve or reject an accountability appeal. Approval reverses the ledger entry."""
    if payload.decision not in (AppealStatus.APPROVED, AppealStatus.REJECTED):
        raise ValidationError("Appeal resolution decision must be 'approved' or 'rejected'.")

    appeal = db.get(AccountabilityAppeal, appeal_id)
    if not appeal:
        raise NotFoundError("Appeal not found.")
    if appeal.status != AppealStatus.PENDING:
        raise ConflictError(f"Appeal is already '{appeal.status.value}'.")

    now = datetime.now(UTC)
    appeal.status = payload.decision
    appeal.resolution_note = payload.resolution_note
    appeal.resolved_by_id = payload.resolved_by_id
    appeal.resolved_at = now

    if payload.decision == AppealStatus.APPROVED:
        entry = db.get(AccountabilityEntry, appeal.entry_id)
        if entry and not entry.is_reversed:
            entry.is_reversed = True
            entry.reversed_at = now
            record_action(
                db,
                actor_type=AuditActorType.STAKEHOLDER,
                actor_id=str(payload.resolved_by_id) if payload.resolved_by_id else None,
                action="accountability.entry_reversed",
                entity_type="accountability_entry",
                entity_id=entry.id,
                evidence={
                    "appeal_id": str(appeal.id),
                    "resolution_note": payload.resolution_note,
                },
            )

    record_action(
        db,
        actor_type=AuditActorType.STAKEHOLDER,
        actor_id=str(payload.resolved_by_id) if payload.resolved_by_id else None,
        action=f"accountability.appeal_{payload.decision.value}",
        entity_type="accountability_appeal",
        entity_id=appeal.id,
        evidence={"entry_id": str(appeal.entry_id), "resolution_note": payload.resolution_note},
    )
    return appeal
