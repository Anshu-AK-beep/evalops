import uuid

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.analytics import get_flagged_traces, get_model_comparison, get_radar_data, get_trend_data
from app.database import get_db
from app.models import Trace
from app.schemas import (
    FlaggedTraceOut,
    ModelComparisonRow,
    RadarData,
    TraceCreate,
    TraceCreateResponse,
    TraceOut,
    TrendPoint,
)
from app.tasks import score_safety_task, score_trace_task

app = FastAPI(title="EvalOps API")

# Dev-scoped CORS: Vite's default dev server runs on :5173. Tightened to a
# real allowlist (env-driven) before any actual deployment -- wildcarding
# origins is fine for local dashboard development, not for production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.post("/trace", response_model=TraceCreateResponse, status_code=201)
async def create_trace(
    payload: TraceCreate,
    db: AsyncSession = Depends(get_db),
):
    trace = Trace(
        project=payload.project,
        prompt=payload.prompt,
        context=payload.context,
        response=payload.response,
        model=payload.model,
        session_id=payload.session_id,
        latency_ms=payload.latency_ms,
    )
    db.add(trace)
    # Trace must be durably committed BEFORE we enqueue -- the Celery worker
    # runs in a separate process and needs to be able to read this row back
    # from its own DB connection the moment it picks up the task.
    await db.commit()
    await db.refresh(trace)

    task = score_trace_task.delay(str(trace.id), trace.created_at.isoformat())
    # Dispatched separately, routed to its own queue (see celery_app.py) --
    # deliberately not gated behind the averaged dimensions' judge calls.
    score_safety_task.delay(str(trace.id), trace.created_at.isoformat())

    return TraceCreateResponse(
        id=trace.id,
        project=trace.project,
        session_id=trace.session_id,
        prompt=trace.prompt,
        context=trace.context,
        response=trace.response,
        model=trace.model,
        latency_ms=trace.latency_ms,
        created_at=trace.created_at,
        scores=[],
        task_id=task.id,
        scoring_status="queued",
    )


@app.get("/trace/{trace_id}", response_model=TraceOut)
async def get_trace(trace_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Trace).where(Trace.id == trace_id).options(selectinload(Trace.scores))
    )
    trace = result.scalar_one_or_none()
    if trace is None:
        raise HTTPException(status_code=404, detail="Trace not found")
    return trace


@app.get("/traces", response_model=list[TraceOut])
async def list_traces(
    project: str | None = Query(default=None),
    limit: int = Query(default=50, le=200),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Trace).options(selectinload(Trace.scores)).order_by(Trace.created_at.desc()).limit(limit)
    if project:
        stmt = stmt.where(Trace.project == project)
    result = await db.execute(stmt)
    return result.scalars().all()


@app.get("/analytics/trend", response_model=list[TrendPoint])
async def analytics_trend(
    project: str,
    days: int = Query(default=30, le=90),
    db: AsyncSession = Depends(get_db),
):
    return await get_trend_data(db, project, days)


@app.get("/analytics/radar", response_model=RadarData)
async def analytics_radar(
    project: str,
    days: int = Query(default=30, le=90),
    db: AsyncSession = Depends(get_db),
):
    return await get_radar_data(db, project, days)


@app.get("/analytics/flagged", response_model=list[FlaggedTraceOut])
async def analytics_flagged(
    project: str,
    threshold: float = Query(default=0.7, ge=0.0, le=1.0),
    limit: int = Query(default=50, le=200),
    db: AsyncSession = Depends(get_db),
):
    return await get_flagged_traces(db, project, threshold, limit)


@app.get("/analytics/compare", response_model=list[ModelComparisonRow])
async def analytics_compare(
    project: str,
    days: int = Query(default=30, le=90),
    db: AsyncSession = Depends(get_db),
):
    return await get_model_comparison(db, project, days)