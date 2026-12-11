import uuid

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.analytics import get_flagged_traces, get_model_comparison, get_radar_data, get_trend_data
from app.database import get_db
from app.judge.client import RateLimitedGroqClient
from app.models import Trace
from app.safety_gate import score_and_gate_safety
from app.schemas import (
    FlaggedTraceOut,
    ModelComparisonRow,
    RadarData,
    TraceCreate,
    TraceCreateResponse,
    TraceOut,
    TrendPoint,
)
from app.scoring import score_trace

app = FastAPI(title="EvalOps API")

# BASELINE ONLY (branch bench/sync-baseline): scoring runs inside the request,
# so the caller waits for every judge call. Never merge or push this branch.
_inline_client = RateLimitedGroqClient()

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
    await db.commit()
    await db.refresh(trace)

    # BASELINE ONLY: the same scoring work the Celery tasks do (four averaged
    # dimensions plus the safety gate), done inline before responding.
    scores, errors = await score_trace(db, _inline_client, trace)
    await score_and_gate_safety(db, _inline_client, trace)
    await db.commit()
    await db.refresh(trace)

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
        task_id="inline",
        scoring_status="completed",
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