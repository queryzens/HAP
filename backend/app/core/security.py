"""Authentication and RBAC foundation for Phase 1."""

import secrets

from fastapi import Depends, Header, HTTPException, status

from app.core.config import Settings, get_settings


def require_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    settings: Settings = Depends(get_settings),
) -> None:
    """Enforce X-API-Key when HAP_API_KEY is configured."""
    if not settings.hap_api_key:
        return
    if not x_api_key or not secrets.compare_digest(x_api_key, settings.hap_api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
        )
