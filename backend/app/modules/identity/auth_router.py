"""Authentication API router: bootstrap, login, and current user."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import ConflictError
from app.core.security import (
    AuthActor,
    create_access_token,
    get_current_actor,
    hash_password,
    verify_password,
)
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import record_action
from app.modules.identity.models import Stakeholder, StakeholderRole
from app.modules.identity.schemas import (
    BootstrapAdminRequest,
    LoginRequest,
    StakeholderRead,
    TokenResponse,
)

auth_router = APIRouter(prefix="/auth", tags=["auth"])


@auth_router.post("/bootstrap", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def bootstrap_admin(
    payload: BootstrapAdminRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Create the initial admin account (only allowed when zero admins exist)."""
    admin_count = (
        db.execute(
            select(func.count(Stakeholder.id)).where(Stakeholder.role == StakeholderRole.ADMIN)
        ).scalar()
        or 0
    )
    if admin_count > 0:
        raise ConflictError("An admin user already exists. Ask an admin to create new users.")

    admin = Stakeholder(
        email=payload.email,
        full_name=payload.full_name,
        role=StakeholderRole.ADMIN,
        timezone=payload.timezone,
        password_hash=hash_password(payload.password),
    )
    db.add(admin)
    db.flush()
    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=str(admin.id),
        action="auth.admin_bootstrapped",
        entity_type="stakeholder",
        entity_id=admin.id,
        evidence={"email": admin.email},
    )
    db.commit()
    db.refresh(admin)
    token = create_access_token(admin, settings)
    return TokenResponse(
        access_token=token,
        stakeholder=StakeholderRead.model_validate(admin),
    )


@auth_router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Authenticate with email and password to receive a JWT access token."""
    user = db.execute(
        select(Stakeholder).where(Stakeholder.email == payload.email)
    ).scalar_one_or_none()
    if (
        not user
        or not user.password_hash
        or not verify_password(payload.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )
    token = create_access_token(user, settings)
    return TokenResponse(
        access_token=token,
        stakeholder=StakeholderRead.model_validate(user),
    )


@auth_router.get("/me", response_model=StakeholderRead)
def get_me(actor: AuthActor = Depends(get_current_actor)) -> Stakeholder:
    """Return the currently authenticated stakeholder."""
    if not actor.stakeholder:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Service API-key caller has no user profile.",
        )
    return actor.stakeholder
