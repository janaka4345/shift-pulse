"""Celery application placeholder sharing the backend image."""

from celery import Celery

from shiftpulse_api.config import get_settings

settings = get_settings()

celery_app = Celery(
    "shiftpulse",
    broker=settings.celery_broker_url or "redis://redis:6379/1",
    backend=settings.celery_result_backend or "redis://redis:6379/2",
)

celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_default_queue="default",
    worker_prefetch_multiplier=1,
    beat_schedule_filename="/tmp/celerybeat-schedule",
)


@celery_app.task(name="shiftpulse.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    return "pong"
