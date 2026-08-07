import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TraceCreate(BaseModel):
    project: str
    prompt: str
    context: list[str] | None = None
    response: str
    model: str
    session_id: str | None = None
    latency_ms: int | None = None


class ScoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dimension: str
    score: float
    reason: str | None
    judge_model: str
    created_at: datetime


class TraceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project: str
    session_id: str | None
    prompt: str
    context: list[str] | None
    response: str
    model: str
    latency_ms: int | None
    created_at: datetime
    scores: list[ScoreOut] = Field(default_factory=list)


class TraceCreateResponse(TraceOut):
    # Phase 2: scoring is async now. scores is always [] at creation time --
    # poll GET /trace/{id} (or check task_id's status) to see them land.
    task_id: str
    scoring_status: str = "queued"


# ---------------- Phase 3: dashboard analytics ----------------

class TrendPoint(BaseModel):
    date: str
    faithfulness: float | None = None
    hallucination: float | None = None
    relevance: float | None = None
    task_completion: float | None = None


class RadarData(BaseModel):
    scores: dict[str, float | None]
    sample_sizes: dict[str, int]


class FlaggedScoreOut(BaseModel):
    dimension: str
    score: float


class FlaggedTraceOut(BaseModel):
    id: str
    created_at: str
    prompt: str
    response: str
    model: str
    scores: list[FlaggedScoreOut]


class ModelComparisonRow(BaseModel):
    model: str
    faithfulness: float | None = None
    hallucination: float | None = None
    relevance: float | None = None
    task_completion: float | None = None
    safety: float | None = None