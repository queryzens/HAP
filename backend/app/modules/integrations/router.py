"""Integrations API router: config management and verified provider webhooks."""

import json
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import require_roles
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import record_action
from app.modules.events.service import ingest_event
from app.modules.identity.models import StakeholderRole
from app.modules.integrations.connectors.base import BaseConnector
from app.modules.integrations.connectors.google_calendar import GoogleCalendarConnector
from app.modules.integrations.connectors.greenhouse import GreenhouseConnector
from app.modules.integrations.connectors.microsoft_outlook import MicrosoftOutlookConnector
from app.modules.integrations.connectors.workday import WorkdayConnector
from app.modules.integrations.connectors.zoho_recruit import ZohoRecruitConnector
from app.modules.integrations.models import IntegrationConfig, IntegrationProvider
from app.modules.integrations.schemas import (
    IntegrationConfigCreate,
    IntegrationConfigRead,
    IntegrationConfigUpdate,
    WebhookIngestResult,
)

CONNECTORS: dict[IntegrationProvider, BaseConnector] = {
    IntegrationProvider.GREENHOUSE: GreenhouseConnector(),
    IntegrationProvider.ZOHO_RECRUIT: ZohoRecruitConnector(),
    IntegrationProvider.WORKDAY: WorkdayConnector(),
    IntegrationProvider.GOOGLE_CALENDAR: GoogleCalendarConnector(),
    IntegrationProvider.MICROSOFT_OUTLOOK: MicrosoftOutlookConnector(),
}

config_router = APIRouter(prefix="/integrations", tags=["integrations"])
webhook_router = APIRouter(prefix="/integrations", tags=["integrations-webhooks"])


@config_router.post(
    "/configs",
    response_model=IntegrationConfigRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(StakeholderRole.ADMIN))],
)
def create_integration_config(
    payload: IntegrationConfigCreate,
    db: Session = Depends(get_db),
) -> IntegrationConfigRead:
    existing = db.execute(
        select(IntegrationConfig).where(IntegrationConfig.provider == payload.provider)
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Integration for '{payload.provider.value}' already exists.")

    cfg = IntegrationConfig(**payload.model_dump())
    db.add(cfg)
    db.flush()
    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="integration.config_created",
        entity_type="integration_config",
        entity_id=cfg.id,
        evidence={"provider": cfg.provider.value, "name": cfg.name},
    )
    db.commit()
    db.refresh(cfg)
    return IntegrationConfigRead.from_orm_safe(cfg)


@config_router.get("/configs", response_model=list[IntegrationConfigRead])
def list_integration_configs(db: Session = Depends(get_db)) -> list[IntegrationConfigRead]:
    rows = list(
        db.execute(select(IntegrationConfig).order_by(IntegrationConfig.provider)).scalars().all()
    )
    return [IntegrationConfigRead.from_orm_safe(row) for row in rows]


@config_router.patch(
    "/configs/{config_id}",
    response_model=IntegrationConfigRead,
    dependencies=[Depends(require_roles(StakeholderRole.ADMIN))],
)
def update_integration_config(
    config_id: uuid.UUID,
    payload: IntegrationConfigUpdate,
    db: Session = Depends(get_db),
) -> IntegrationConfigRead:
    cfg = db.get(IntegrationConfig, config_id)
    if not cfg:
        raise NotFoundError("Integration config not found.")
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(cfg, field, value)
    safe_evidence = {k: ("***" if k == "webhook_secret" else v) for k, v in updates.items()}
    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="integration.config_updated",
        entity_type="integration_config",
        entity_id=cfg.id,
        evidence=safe_evidence,
    )
    db.commit()
    db.refresh(cfg)
    return IntegrationConfigRead.from_orm_safe(cfg)


@webhook_router.post("/{provider}/webhook", response_model=WebhookIngestResult)
async def receive_provider_webhook(
    provider: IntegrationProvider,
    request: Request,
    validation_token: str | None = Query(default=None, alias="validationToken"),
    db: Session = Depends(get_db),
) -> WebhookIngestResult | Response:
    """Receive, verify, normalize, and ingest webhooks from ATS/Calendar providers."""
    # Microsoft Graph subscription validation handshake
    if validation_token is not None:
        return Response(content=validation_token, media_type="text/plain", status_code=200)

    connector = CONNECTORS.get(provider)
    if not connector:
        raise NotFoundError(f"Unsupported integration provider '{provider.value}'.")

    cfg = db.execute(
        select(IntegrationConfig).where(IntegrationConfig.provider == provider)
    ).scalar_one_or_none()
    if cfg and not cfg.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Integration '{provider.value}' is disabled.",
        )

    raw_body = await request.body()
    headers = dict(request.headers)

    if cfg and cfg.webhook_secret:
        if not connector.verify_webhook(headers, raw_body, cfg.webhook_secret):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid webhook signature or token.",
            )

    try:
        payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON payload."
        ) from exc

    canonical_events = connector.parse_webhook(db, headers, payload)
    created_count = 0
    duplicate_count = 0

    for evt in canonical_events:
        _, created = ingest_event(db, evt)
        if created:
            created_count += 1
        else:
            duplicate_count += 1

    if cfg:
        cfg.last_synced_at = datetime.now(UTC)

    db.commit()
    return WebhookIngestResult(
        provider=provider,
        events_received=len(canonical_events),
        events_created=created_count,
        events_duplicate=duplicate_count,
    )
