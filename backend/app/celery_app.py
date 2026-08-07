"""Celery application instance. Broker and result backend are both Redis --
no separate result store needed at this scale."""
from celery import Celery
from celery.schedules import crontab

from app.config import settings

celery_app = Celery(
    "evalops",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.tasks"],  # lets Celery discover tasks without a manual
                             # circular import between this module and tasks.py
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    broker_connection_retry_on_startup=True,  # silences the Celery 6.0 deprecation warning
    # Safety gets its own queue so it doesn't sit behind the 4 averaged
    # dimensions' rate-limited judge calls in score_trace_task -- the whole
    # point of "real-time alerting" is not queueing behind ~9-10s of other
    # judge calls first. A single local worker (--pool=solo) consuming both
    # queues won't get true parallelism, but this is the correct routing for
    # how it would actually scale with multiple workers/queues in production.
    task_routes={
        "score_safety_task": {"queue": "safety"},
    },
    # Phase 4: batch test-suite promotion runs periodically, not immediately
    # (that's what distinguishes it from safety's immediate-promotion path).
    # Requires a SEPARATE `celery beat` process running alongside the worker
    # -- beat only schedules, it doesn't execute; the worker still does the
    # actual work when the scheduled task fires.
    beat_schedule={
        "promote-failures-hourly": {
            "task": "promote_failures_task",
            "schedule": crontab(minute=0),  # top of every hour
        },
    },
)