"""Events API router."""

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.modules.events.models import EventProcessingStatus, IngestedEvent
from app.modules.events.schemas import EventCreate, EventIngestResponse, EventRead
from app.modules.events.service import ingest_event

router = APIRouter(prefix="/events", tags=["events"])


@router.post("", response_model=EventIngestResponse)
def post_event(
    payload: EventCreate,
    response: Response,
    db: Session = Depends(get_db),
) -> EventIngestResponse:
    """Ingest a canonical hiring event idempotently."""
    event, created = ingest_event(db, payload)
    if created:
        db.commit()
        db.refresh(event)
        response.status_code = status.HTTP_201_CREATED
    else:
        response.status_code = status.HTTP_200_OK
    return EventIngestResponse(event=EventRead.model_validate(event), duplicate=not created)


@router.get("", response_model=list[EventRead])
def list_events(
    event_type: str | None = None,
    source_system: str | None = None,
    processing_status: EventProcessingStatus | None = None,
    candidate_id: uuid.UUID | None = None,
    requisition_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[IngestedEvent]:
    stmt = select(IngestedEvent).order_by(desc(IngestedEvent.received_at))
    if event_type:
        stmt = stmt.where(IngestedEvent.event_type == event_type)
    if source_system:
        stmt = stmt.where(IngestedEvent.source_system == source_system)
    if processing_status:
        stmt = stmt.where(IngestedEvent.processing_status == processing_status)
    if candidate_id:
        stmt = stmt.where(IngestedEvent.candidate_id == candidate_id)
    if requisition_id:
        stmt = stmt.where(IngestedEvent.requisition_id == requisition_id)
    stmt = stmt.limit(limit).offset(offset)
    return list(db.execute(stmt).scalars().all())


@router.get("/{event_id}", response_model=EventRead)
def get_event(event_id: uuid.UUID, db: Session = Depends(get_db)) -> IngestedEvent:
    event = db.get(IngestedEvent, event_id)
    if not event:
        raise NotFoundError("Event not found.")
    return event
