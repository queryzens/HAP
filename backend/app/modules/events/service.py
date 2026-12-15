"""Event ingestion and processing service."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationError
from app.modules.accountability.models import IncidentType, SubjectGroup
from app.modules.accountability.service import record_incident
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import record_action
from app.modules.events.models import EventProcessingStatus, IngestedEvent
from app.modules.events.schemas import CanonicalEventType, EventCreate
from app.modules.hiring.models import (
    Application,
    ApplicationStatus,
    AttendanceStatus,
    AwaitingParty,
    Interview,
    InterviewStatus,
    Requisition,
    RequisitionStatus,
)
from app.modules.sla.models import SLAActivityType, SLAEntityType, SLATimer, SLATimerStatus
from app.modules.sla.service import complete_timers_for_entity, start_timer_for_activity


def _hash_payload(payload: dict) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _parse_iso_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)


def _get_or_create_interview(db: Session, event: IngestedEvent) -> Interview:
    external_interview_id = event.payload.get("interview_external_id")
    if not external_interview_id:
        raise ValidationError("payload.interview_external_id is required for interview events.")

    interview = db.execute(
        select(Interview).where(Interview.external_id == external_interview_id)
    ).scalar_one_or_none()
    if interview:
        return interview

    if not event.application_id:
        raise ValidationError("application_id is required when creating an interview.")
    if not db.get(Application, event.application_id):
        raise NotFoundError("Application not found.")

    interview = Interview(
        external_id=external_interview_id,
        application_id=event.application_id,
        scheduled_start=_parse_iso_dt(event.payload.get("scheduled_start")),
        scheduled_end=_parse_iso_dt(event.payload.get("scheduled_end")),
        interviewer_ids=event.payload.get("interviewer_ids", []),
    )
    db.add(interview)
    db.flush()
    return interview


def _score_completed_sla_timers(
    db: Session,
    timers: list[SLATimer],
    *,
    subject_group: SubjectGroup,
    on_time_incident: IncidentType,
    late_incident: IncidentType,
    source_event: IngestedEvent,
) -> None:
    """Record accountability points when an SLA timer completes on time or breaches."""
    for timer in timers:
        if not timer.responsible_stakeholder_id:
            continue
        incident = on_time_incident if timer.status == SLATimerStatus.COMPLETED else late_incident
        record_incident(
            db,
            subject_group=subject_group,
            subject_id=timer.responsible_stakeholder_id,
            incident_type=incident,
            incident_key=f"sla_timer:{timer.id}",
            evidence={
                "sla_timer_id": str(timer.id),
                "due_at": timer.due_at.isoformat(),
                "completed_at": timer.completed_at.isoformat() if timer.completed_at else None,
                "status": timer.status.value,
            },
            source_event_id=source_event.id,
            sla_timer_id=timer.id,
        )


def _apply_event_projections(db: Session, event: IngestedEvent) -> None:
    """Apply state updates to hiring entities and SLA timers based on canonical event type."""
    etype = CanonicalEventType(event.event_type)
    app_record = db.get(Application, event.application_id) if event.application_id else None
    req_record = db.get(Requisition, event.requisition_id) if event.requisition_id else None

    if etype == CanonicalEventType.CANDIDATE_APPLIED:
        if not app_record:
            raise ValidationError("application_id is required for candidate.applied.")
        app_record.last_activity_at = event.occurred_at
        app_record.awaiting_party = AwaitingParty.COMPANY
        start_timer_for_activity(
            db,
            activity_type=SLAActivityType.CANDIDATE_STATUS_UPDATE,
            entity_type=SLAEntityType.APPLICATION,
            entity_id=app_record.id,
            responsible_stakeholder_id=app_record.owner_stakeholder_id,
            started_at=event.occurred_at,
        )

    elif etype == CanonicalEventType.APPLICATION_STAGE_CHANGED:
        if not app_record:
            raise ValidationError("application_id is required for application.stage_changed.")
        new_stage = event.payload.get("stage")
        if new_stage:
            app_record.current_stage = str(new_stage)
        app_record.last_activity_at = event.occurred_at
        completed_timers = complete_timers_for_entity(
            db,
            entity_type=SLAEntityType.APPLICATION,
            entity_id=app_record.id,
            completed_at=event.occurred_at,
        )
        _score_completed_sla_timers(
            db,
            completed_timers,
            subject_group=SubjectGroup.RECRUITER,
            on_time_incident=IncidentType.STATUS_UPDATE_ON_TIME,
            late_incident=IncidentType.STATUS_UPDATE_OVERDUE,
            source_event=event,
        )
        start_timer_for_activity(
            db,
            activity_type=SLAActivityType.CANDIDATE_STATUS_UPDATE,
            entity_type=SLAEntityType.APPLICATION,
            entity_id=app_record.id,
            responsible_stakeholder_id=app_record.owner_stakeholder_id,
            started_at=event.occurred_at,
        )

    elif etype in (
        CanonicalEventType.INTERVIEW_SCHEDULED,
        CanonicalEventType.INTERVIEW_RESCHEDULED,
    ):
        interview = _get_or_create_interview(db, event)
        interview.status = (
            InterviewStatus.SCHEDULED
            if etype == CanonicalEventType.INTERVIEW_SCHEDULED
            else InterviewStatus.RESCHEDULED
        )
        if "scheduled_start" in event.payload:
            interview.scheduled_start = _parse_iso_dt(event.payload.get("scheduled_start"))
        if "scheduled_end" in event.payload:
            interview.scheduled_end = _parse_iso_dt(event.payload.get("scheduled_end"))
        if "interviewer_ids" in event.payload:
            interview.interviewer_ids = event.payload["interviewer_ids"]

    elif etype == CanonicalEventType.INTERVIEW_CANCELLED:
        interview = _get_or_create_interview(db, event)
        interview.status = InterviewStatus.CANCELLED
        complete_timers_for_entity(
            db,
            entity_type=SLAEntityType.INTERVIEW,
            entity_id=interview.id,
            completed_at=event.occurred_at,
        )
        start_timer_for_activity(
            db,
            activity_type=SLAActivityType.CANCELLATION_NOTICE,
            entity_type=SLAEntityType.INTERVIEW,
            entity_id=interview.id,
            responsible_stakeholder_id=event.actor_stakeholder_id,
            started_at=event.occurred_at,
        )

    elif etype == CanonicalEventType.INTERVIEW_ATTENDANCE_VERIFIED:
        interview = _get_or_create_interview(db, event)
        raw_attendance = event.payload.get("attendance_status")
        if not raw_attendance:
            raise ValidationError("payload.attendance_status is required.")
        attendance = AttendanceStatus(raw_attendance)
        interview.attendance_status = attendance
        parent_app = app_record or db.get(Application, interview.application_id)
        if attendance == AttendanceStatus.ATTENDED:
            interview.status = InterviewStatus.COMPLETED
            start_timer_for_activity(
                db,
                activity_type=SLAActivityType.INTERVIEW_FEEDBACK,
                entity_type=SLAEntityType.INTERVIEW,
                entity_id=interview.id,
                responsible_stakeholder_id=event.actor_stakeholder_id,
                started_at=event.occurred_at,
            )
            if parent_app:
                record_incident(
                    db,
                    subject_group=SubjectGroup.CANDIDATE,
                    subject_id=parent_app.candidate_id,
                    incident_type=IncidentType.CANDIDATE_ATTENDED_INTERVIEW,
                    incident_key=f"interview:{interview.id}:attended",
                    evidence={
                        "interview_id": str(interview.id),
                        "attendance_status": attendance.value,
                    },
                    source_event_id=event.id,
                )
        elif attendance == AttendanceStatus.CANDIDATE_NO_SHOW and parent_app:
            record_incident(
                db,
                subject_group=SubjectGroup.CANDIDATE,
                subject_id=parent_app.candidate_id,
                incident_type=IncidentType.CANDIDATE_VERIFIED_NO_SHOW,
                incident_key=f"interview:{interview.id}:no_show",
                evidence={
                    "interview_id": str(interview.id),
                    "attendance_status": attendance.value,
                },
                source_event_id=event.id,
            )

    elif etype == CanonicalEventType.INTERVIEW_FEEDBACK_SUBMITTED:
        interview = _get_or_create_interview(db, event)
        interview.feedback_submitted_at = event.occurred_at
        completed_timers = complete_timers_for_entity(
            db,
            entity_type=SLAEntityType.INTERVIEW,
            entity_id=interview.id,
            completed_at=event.occurred_at,
        )
        _score_completed_sla_timers(
            db,
            completed_timers,
            subject_group=SubjectGroup.INTERVIEWER,
            on_time_incident=IncidentType.INTERVIEW_FEEDBACK_ON_TIME,
            late_incident=IncidentType.INTERVIEW_FEEDBACK_LATE,
            source_event=event,
        )

    elif etype == CanonicalEventType.HIRING_DECISION_RECORDED:
        if not app_record:
            raise ValidationError("application_id is required for hiring.decision_recorded.")
        app_record.last_activity_at = event.occurred_at
        start_timer_for_activity(
            db,
            activity_type=SLAActivityType.DECISION_COMMUNICATION,
            entity_type=SLAEntityType.APPLICATION,
            entity_id=app_record.id,
            responsible_stakeholder_id=app_record.owner_stakeholder_id,
            started_at=event.occurred_at,
        )

    elif etype == CanonicalEventType.OFFER_RELEASED:
        if not app_record:
            raise ValidationError("application_id is required for offer.released.")
        app_record.status = ApplicationStatus.OFFER_EXTENDED
        app_record.awaiting_party = AwaitingParty.CANDIDATE
        app_record.last_activity_at = event.occurred_at
        complete_timers_for_entity(
            db,
            entity_type=SLAEntityType.APPLICATION,
            entity_id=app_record.id,
            completed_at=event.occurred_at,
        )

    elif etype in (CanonicalEventType.OFFER_ACCEPTED, CanonicalEventType.OFFER_REJECTED):
        if not app_record:
            raise ValidationError("application_id is required for offer outcome events.")
        app_record.status = (
            ApplicationStatus.HIRED
            if etype == CanonicalEventType.OFFER_ACCEPTED
            else ApplicationStatus.REJECTED
        )
        app_record.awaiting_party = AwaitingParty.NONE
        app_record.last_activity_at = event.occurred_at
        complete_timers_for_entity(
            db,
            entity_type=SLAEntityType.APPLICATION,
            entity_id=app_record.id,
            completed_at=event.occurred_at,
        )

    elif etype == CanonicalEventType.REQUISITION_PAUSED:
        if not req_record:
            raise ValidationError("requisition_id is required for requisition.paused.")
        req_record.status = RequisitionStatus.PAUSED

    elif etype == CanonicalEventType.REQUISITION_CLOSED:
        if not req_record:
            raise ValidationError("requisition_id is required for requisition.closed.")
        req_record.status = RequisitionStatus.CLOSED
        req_record.closed_at = event.occurred_at


def ingest_event(db: Session, event_in: EventCreate) -> tuple[IngestedEvent, bool]:
    """Ingest a canonical event idempotently. Returns (event, created)."""
    existing = db.execute(
        select(IngestedEvent).where(
            IngestedEvent.source_system == event_in.source_system,
            IngestedEvent.external_event_id == event_in.external_event_id,
        )
    ).scalar_one_or_none()
    if existing:
        return existing, False

    event = IngestedEvent(
        external_event_id=event_in.external_event_id,
        source_system=event_in.source_system,
        event_type=event_in.event_type.value,
        occurred_at=event_in.occurred_at,
        candidate_id=event_in.candidate_id,
        requisition_id=event_in.requisition_id,
        application_id=event_in.application_id,
        actor_stakeholder_id=event_in.actor_stakeholder_id,
        payload=event_in.payload,
        payload_hash=_hash_payload(event_in.payload),
        processing_status=EventProcessingStatus.PENDING,
    )
    db.add(event)
    db.flush()

    _apply_event_projections(db, event)
    event.processing_status = EventProcessingStatus.PROCESSED

    record_action(
        db,
        actor_type=AuditActorType.INTEGRATION,
        actor_id=event.source_system,
        action="event.ingested",
        entity_type="ingested_event",
        entity_id=event.id,
        evidence={
            "external_event_id": event.external_event_id,
            "event_type": event.event_type,
            "payload_hash": event.payload_hash,
        },
    )
    return event, True
