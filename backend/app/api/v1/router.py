"""API v1 router aggregating all domain module routers."""

from fastapi import APIRouter, Depends

from app.core.security import require_api_key
from app.modules.accountability.router import router as accountability_router
from app.modules.audit.router import router as audit_router
from app.modules.events.router import router as events_router
from app.modules.hiring.router import router as hiring_router
from app.modules.identity.router import router as identity_router
from app.modules.notifications.router import router as notifications_router
from app.modules.sla.router import router as sla_router

api_v1_router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(require_api_key)],
)

api_v1_router.include_router(identity_router)
api_v1_router.include_router(hiring_router)
api_v1_router.include_router(events_router)
api_v1_router.include_router(sla_router)
api_v1_router.include_router(accountability_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(audit_router)
