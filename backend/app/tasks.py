"""
Celery task(s) for async scoring.

The task itself is a thin sync wrapper: Celery's execution model is
fundamentally synchronous per-task, so we call run_async() around an async
function that does the real work (DB fetch, judge calls, DB writes) -- this
reuses Phase 1's score_trace() unchanged rather than duplicating it in a sync
form.

Each task creates and disposes its own async DB engine, scoped to that task's
own event loop -- reusing a module-level async engine across many independent
asyncio.run() calls (one per task, over a worker process's lifetime) risks
pooled connections ending up tied to an already-closed loop.
"""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.asyncio_compat import run_async
from app.celery_app import celery_app
from app.config import settings
from app.judge.client import RateLimitedGroqClient
from app.models import Trace
from app.promotion import promote_failures
from app.safety_gate import score_and_gate_safety
from app.scoring import score_trace

# One client per worker PROCESS, not per task -- rate-limit pacing state has
# to persist across calls within a process to mean anything. On Windows,
# Celery's --pool=solo means one process total, so this is a correct global
# rate limit in that mode. With multiple worker processes (e.g. Linux prod
# with the default prefork pool), each process paces independently -- a real
# limitation, not fixed here; a distributed (Redis-backed) rate limiter would
# be the actual fix, flagged as deferred rather than solved.
_worker_groq_client: RateLimitedGroqClient | None = None


def _get_worker_groq_client() -> RateLimitedGroqClient:
    global _worker_groq_client
    if _worker_groq_client is None:
        _worker_groq_client = RateLimitedGroqClient()
    return _worker_groq_client


async def _score_trace_async(trace_id: str, trace_created_at_iso: str) -> dict:
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            trace_created_at = datetime.fromisoformat(trace_created_at_iso)
            result = await session.execute(
                select(Trace).where(Trace.id == trace_id, Trace.created_at == trace_created_at)
            )
            trace = result.scalar_one()

            client = _get_worker_groq_client()
            scores, errors = await score_trace(session, client, trace)
            await session.commit()

            return {
                "trace_id": str(trace.id),
                "scored_dimensions": [s.dimension for s in scores],
                "errors": errors,
            }
    finally:
        await engine.dispose()


@celery_app.task(name="score_trace_task", bind=True, max_retries=2)
def score_trace_task(self, trace_id: str, trace_created_at_iso: str) -> dict:
    return run_async(_score_trace_async(trace_id, trace_created_at_iso))


async def _score_safety_async(trace_id: str, trace_created_at_iso: str) -> dict:
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            trace_created_at = datetime.fromisoformat(trace_created_at_iso)
            result = await session.execute(
                select(Trace).where(Trace.id == trace_id, Trace.created_at == trace_created_at)
            )
            trace = result.scalar_one()

            client = _get_worker_groq_client()
            score, alert, test_case, error = await score_and_gate_safety(session, client, trace)
            await session.commit()

            return {
                "trace_id": str(trace.id),
                "safety_score": score.score if score else None,
                "floor_violated": alert is not None,
                "promoted_to_test_cases": test_case is not None,
                "error": error,
            }
    finally:
        await engine.dispose()


@celery_app.task(name="score_safety_task", bind=True, max_retries=2)
def score_safety_task(self, trace_id: str, trace_created_at_iso: str) -> dict:
    return run_async(_score_safety_async(trace_id, trace_created_at_iso))


async def _promote_failures_async(hours: int) -> dict:
    # Embedding computation (sentence-transformers) is CPU-bound and
    # synchronous -- called directly inside this async function, which just
    # blocks the task's event loop briefly per candidate. Fine here since
    # nothing else is happening concurrently within this task.
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            return await promote_failures(session, hours=hours)
    finally:
        await engine.dispose()


@celery_app.task(name="promote_failures_task", bind=True, max_retries=1)
def promote_failures_task(self, hours: int = 24) -> dict:
    return run_async(_promote_failures_async(hours))