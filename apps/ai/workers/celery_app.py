"""Celery application configuration."""
from celery import Celery
from utils import settings, logger

# Create Celery app
celery_app = Celery(
    'ekos_document_processing',
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend
)

# Configure Celery
celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max
    task_soft_time_limit=3000,  # 50 minutes soft limit
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=50,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
)

# Import tasks to register them
from workers import document_tasks

logger.info("Celery application configured",
           broker=settings.celery_broker_url,
           backend=settings.celery_result_backend)
