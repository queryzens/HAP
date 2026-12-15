"""Identity API router for managing internal stakeholders."""

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ConflictError
from app.core.security import hash_password, require_roles
from app.modules.audit.models import AuditActorType
from app.modules.audit.service import record_action
from app.modules.identity.models import Stakeholder, StakeholderRole
from app.modules.identity.schemas import StakeholderCreate, StakeholderRead

router = APIRouter(prefix="/stakeholders", tags=["identity"])


@router.post(
    "",
    response_model=StakeholderRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(StakeholderRole.ADMIN))],
)
def create_stakeholder(
    payload: StakeholderCreate,
    db: Session = Depends(get_db),
) -> Stakeholder:
    """Register a new internal stakeholder (admin only)."""
    existing = db.execute(
        select(Stakeholder).where(Stakeholder.email == payload.email)
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Stakeholder with email '{payload.email}' already exists.")

    data = payload.model_dump(exclude={"password"})
    if payload.password:
        data["password_hash"] = hash_password(payload.password)
    stakeholder = Stakeholder(**data)
    db.add(stakeholder)
    db.flush()

    record_action(
        db,
        actor_type=AuditActorType.SYSTEM,
        actor_id=None,
        action="stakeholder.created",
        entity_type="stakeholder",
        entity_id=stakeholder.id,
        evidence={"email": stakeholder.email, "role": stakeholder.role.value},
    )
    db.commit()
    db.refresh(stakeholder)
    return stakeholder


@router.get("", response_model=list[StakeholderRead])
def list_stakeholders(
    role: StakeholderRole | None = None,
    db: Session = Depends(get_db),
) -> list[Stakeholder]:
    """List internal stakeholders."""
    stmt = select(Stakeholder).order_by(Stakeholder.full_name)
    if role:
        stmt = stmt.where(Stakeholder.role == role)
    return list(db.execute(stmt).scalars().all())
