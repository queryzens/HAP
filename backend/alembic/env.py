"""Alembic environment configuration."""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.core.config import get_settings
from app.core.database import Base

# Import all models so Base.metadata registers every table.
from app.modules.accountability.models import (  # noqa: F401
    AccountabilityAppeal,
    AccountabilityEntry,
    ScoringRule,
)
from app.modules.audit.models import AuditLog  # noqa: F401
from app.modules.events.models import IngestedEvent  # noqa: F401
from app.modules.hiring.models import (  # noqa: F401
    Application,
    Candidate,
    Interview,
    Requisition,
)
from app.modules.identity.models import Stakeholder  # noqa: F401
from app.modules.integrations.models import IntegrationConfig  # noqa: F401
from app.modules.notifications.models import NotificationLog  # noqa: F401
from app.modules.sla.models import Holiday, SLAPolicy, SLATimer  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_url() -> str:
    return get_settings().database_url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = get_url()
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
