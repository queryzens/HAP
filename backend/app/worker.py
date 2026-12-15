"""Celery worker and Beat schedule for background SLA sweeps and notifications."""

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.modules.sla.service import sweep_sla_timers

settings = get_settings()

celery_app = Celery(
    "hap_worker",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    timezone="UTC",
    enable_utc=True,
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    beat_schedule={
        "sweep-sla-timers-every-15-minutes": {
            "task": "hap.sweep_sla_timers",
            "schedule": crontab(minute="*/15"),
        },
    },
)


@celery_app.task(name="hap.sweep_sla_timers")
def sweep_sla_timers_task(reminder_window_minutes: int = 240) -> dict[str, int]:
    """Periodic task that marks breached SLA timers and sends reminders/escalations."""
    db = SessionLocal()
    try:
        result = sweep_sla_timers(db, reminder_window_minutes=reminder_window_minutes)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
