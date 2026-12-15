"""Authentication, password hashing, JWT tokens, and RBAC dependencies."""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.modules.identity.models import Stakeholder, StakeholderRole

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthActor:
    """Authenticated caller (either a Stakeholder JWT user or an API-key service)."""

    stakeholder: Stakeholder | None
    is_service: bool = False

    @property
    def role(self) -> StakeholderRole | None:
        return self.stakeholder.role if self.stakeholder else None


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def create_access_token(stakeholder: Stakeholder, settings: Settings) -> str:
    """Issue a signed JWT access token for an active stakeholder."""
    now = datetime.now(UTC)
    payload = {
        "sub": str(stakeholder.id),
        "role": stakeholder.role.value,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def get_current_actor(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> AuthActor:
    """Authenticate caller via Bearer JWT or X-API-Key."""
    if credentials and credentials.credentials:
        try:
            payload = jwt.decode(
                credentials.credentials,
                settings.jwt_secret_key,
                algorithms=[settings.jwt_algorithm],
            )
            sub = uuid.UUID(str(payload["sub"]))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired bearer token.",
            ) from exc

        stakeholder = db.get(Stakeholder, sub)
        if not stakeholder or not stakeholder.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive or does not exist.",
            )
        return AuthActor(stakeholder=stakeholder, is_service=False)

    if settings.hap_api_key and x_api_key:
        if secrets.compare_digest(x_api_key, settings.hap_api_key):
            return AuthActor(stakeholder=None, is_service=True)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key.",
        )

    if not settings.auth_required:
        return AuthActor(stakeholder=None, is_service=True)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required (Bearer token or X-API-Key).",
    )


def require_roles(*allowed_roles: StakeholderRole):
    """Dependency factory enforcing that the caller holds one of allowed_roles."""

    def _checker(actor: AuthActor = Depends(get_current_actor)) -> AuthActor:
        if actor.is_service:
            return actor
        if actor.stakeholder and actor.stakeholder.role in allowed_roles:
            return actor
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions for this action.",
        )

    return _checker
