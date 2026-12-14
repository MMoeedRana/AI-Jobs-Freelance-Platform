"""Celery app (Redis broker + result backend).

Run:  celery -A app.worker.celery_app worker --loglevel=INFO
      celery -A app.worker.celery_app beat --loglevel=INFO   (schedules ingestion)
"""

from __future__ import annotations

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "nuvra", broker=settings.redis_url, backend=settings.redis_url, include=["app.worker.tasks"]
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,  # re-deliver if a worker dies mid-task
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,  # fair scheduling for long AI/OCR jobs
    task_time_limit=300,
    task_soft_time_limit=240,
    result_expires=3600,
    broker_connection_retry_on_startup=True,
    task_routes={
        "ai.*": {"queue": "ai"},
        "system.*": {"queue": "default"},
        "documents.*": {"queue": "default"},
        "ingestion.*": {"queue": "default"},
        "ml.*": {"queue": "default"},
    },
    # Run with: celery -A app.worker.celery_app beat
    beat_schedule={
        "ingestion-due-sources": {"task": "ingestion.schedule_due", "schedule": 15 * 60},
    },
    task_default_queue="default",
)
