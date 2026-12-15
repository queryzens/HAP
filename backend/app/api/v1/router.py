"""API v1 router aggregating all domain module routers."""

from fastapi import APIRouter, Depends

from app.core.security import get_current_actor
from app.modules.accountability.router import router as accountability_router
from app.modules.audit.router import router as audit_router
from app.modules.events.router import router as events_router
from app.modules.hiring.router import router as hiring_router
from app.modules.identity.auth_router import auth_router
from app.modules.identity.router import router as identity_router
from app.modules.integrations.router import (
    config_router as integrations_config_router,
)
from app.modules.integrations.router import (
    webhook_router as integrations_webhook_router,
)
from app.modules.notifications.router import router as notifications_router
from app.modules.reports.router import router as reports_router
from app.modules.sla.router import router as sla_router

api_v1_router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(get_current_actor)],
)

api_v1_router.include_router(identity_router)
api_v1_router.include_router(hiring_router)
api_v1_router.include_router(events_router)
api_v1_router.include_router(sla_router)
api_v1_router.include_router(accountability_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(integrations_config_router)
api_v1_router.include_router(reports_router)
api_v1_router.include_router(audit_router)

# Public endpoints (auth login/bootstrap + provider-signed webhooks)
public_v1_router = APIRouter(prefix="/api/v1")
public_v1_router.include_router(auth_router)
public_v1_router.include_router(integrations_webhook_router)
