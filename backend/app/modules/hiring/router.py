"""Hiring API router for requisitions, candidates, applications, and interviews."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import record_action
from app.modules.hiring.models import Application, Candidate, Interview, Requisition
from app.modules.hiring.schemas import (
    ApplicationCreate,
    ApplicationRead,
    CandidateCreate,
    CandidateRead,
    InterviewRead,
    RequisitionCreate,
    RequisitionRead,
)

router = APIRouter(tags=["hiring"])


@router.post("/candidates", response_model=CandidateRead, status_code=status.HTTP_201_CREATED)
def create_candidate(payload: CandidateCreate, db: Session = Depends(get_db)) -> Candidate:
    """Register a candidate record."""
    existing = db.execute(
        select(Candidate).where(Candidate.external_id == payload.external_id)
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Candidate '{payload.external_id}' already exists.")

    candidate = Candidate(**payload.model_dump())
    db.add(candidate)
    db.flush()
    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="candidate.created",
        entity_type="candidate",
        entity_id=candidate.id,
        evidence={"external_id": candidate.external_id},
    )
    db.commit()
    db.refresh(candidate)
    return candidate


@router.get("/candidates", response_model=list[CandidateRead])
def list_candidates(db: Session = Depends(get_db)) -> list[Candidate]:
    return list(db.execute(select(Candidate).order_by(Candidate.created_at.desc())).scalars().all())


@router.get("/candidates/{candidate_id}", response_model=CandidateRead)
def get_candidate(candidate_id: uuid.UUID, db: Session = Depends(get_db)) -> Candidate:
    candidate = db.get(Candidate, candidate_id)
    if not candidate:
        raise NotFoundError("Candidate not found.")
    return candidate


@router.post("/requisitions", response_model=RequisitionRead, status_code=status.HTTP_201_CREATED)
def create_requisition(payload: RequisitionCreate, db: Session = Depends(get_db)) -> Requisition:
    """Register a job requisition."""
    existing = db.execute(
        select(Requisition).where(Requisition.external_id == payload.external_id)
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Requisition '{payload.external_id}' already exists.")

    req = Requisition(**payload.model_dump())
    db.add(req)
    db.flush()
    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="requisition.created",
        entity_type="requisition",
        entity_id=req.id,
        evidence={"external_id": req.external_id, "title": req.title},
    )
    db.commit()
    db.refresh(req)
    return req


@router.get("/requisitions", response_model=list[RequisitionRead])
def list_requisitions(db: Session = Depends(get_db)) -> list[Requisition]:
    return list(
        db.execute(select(Requisition).order_by(Requisition.created_at.desc())).scalars().all()
    )


@router.get("/requisitions/{requisition_id}", response_model=RequisitionRead)
def get_requisition(requisition_id: uuid.UUID, db: Session = Depends(get_db)) -> Requisition:
    req = db.get(Requisition, requisition_id)
    if not req:
        raise NotFoundError("Requisition not found.")
    return req


@router.post("/applications", response_model=ApplicationRead, status_code=status.HTTP_201_CREATED)
def create_application(payload: ApplicationCreate, db: Session = Depends(get_db)) -> Application:
    """Create an application linking a candidate and requisition."""
    existing = db.execute(
        select(Application).where(Application.external_id == payload.external_id)
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Application '{payload.external_id}' already exists.")
    if not db.get(Candidate, payload.candidate_id):
        raise NotFoundError("Candidate not found.")
    if not db.get(Requisition, payload.requisition_id):
        raise NotFoundError("Requisition not found.")

    app_record = Application(**payload.model_dump())
    db.add(app_record)
    db.flush()
    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="application.created",
        entity_type="application",
        entity_id=app_record.id,
        evidence={
            "external_id": app_record.external_id,
            "candidate_id": str(app_record.candidate_id),
            "requisition_id": str(app_record.requisition_id),
        },
    )
    db.commit()
    db.refresh(app_record)
    return app_record


@router.get("/applications", response_model=list[ApplicationRead])
def list_applications(
    requisition_id: uuid.UUID | None = None,
    candidate_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
) -> list[Application]:
    stmt = select(Application).order_by(Application.created_at.desc())
    if requisition_id:
        stmt = stmt.where(Application.requisition_id == requisition_id)
    if candidate_id:
        stmt = stmt.where(Application.candidate_id == candidate_id)
    return list(db.execute(stmt).scalars().all())


@router.get("/applications/{application_id}", response_model=ApplicationRead)
def get_application(application_id: uuid.UUID, db: Session = Depends(get_db)) -> Application:
    app_record = db.get(Application, application_id)
    if not app_record:
        raise NotFoundError("Application not found.")
    return app_record


@router.get("/interviews", response_model=list[InterviewRead])
def list_interviews(
    application_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
) -> list[Interview]:
    stmt = select(Interview).order_by(Interview.created_at.desc())
    if application_id:
        stmt = stmt.where(Interview.application_id == application_id)
    return list(db.execute(stmt).scalars().all())


@router.get("/interviews/{interview_id}", response_model=InterviewRead)
def get_interview(interview_id: uuid.UUID, db: Session = Depends(get_db)) -> Interview:
    interview = db.get(Interview, interview_id)
    if not interview:
        raise NotFoundError("Interview not found.")
    return interview
