"""
Aggregation queries backing the Phase 3 dashboard. Raw SQL via SQLAlchemy's
text() rather than the ORM -- these are read-heavy GROUP BY aggregations,
not a good fit for object-mapping overhead.
"""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Safety excluded from trend/comparison views -- it's a gate snapshot, not a
# trend, consistent with drift_baselines' existing exclusion. Radar DOES
# include it, since radar is a current-state snapshot, not a time series.
AVERAGED_DIMENSIONS = ["faithfulness", "hallucination", "relevance", "task_completion"]
ALL_DIMENSIONS = AVERAGED_DIMENSIONS + ["safety"]


async def get_trend_data(session: AsyncSession, project: str, days: int = 30) -> list[dict]:
    """Daily average score per averaged dimension, pivoted so each row has
    all 4 dimensions -- the shape a multi-line chart wants from one fetch."""
    rows = (
        await session.execute(
            text(
                """
                SELECT
                    date_trunc('day', s.created_at) AS day,
                    s.dimension,
                    AVG(s.score) AS avg_score
                FROM scores s
                JOIN traces t ON t.id = s.trace_id AND t.created_at = s.trace_created_at
                WHERE t.project = :project
                  AND s.dimension = ANY(:dimensions)
                  AND s.created_at >= now() - (:days || ' days')::interval
                GROUP BY day, s.dimension
                ORDER BY day
                """
            ),
            {"project": project, "dimensions": AVERAGED_DIMENSIONS, "days": days},
        )
    ).all()

    by_day: dict[str, dict] = {}
    for row in rows:
        day_key = row.day.date().isoformat()
        by_day.setdefault(day_key, {"date": day_key})
        by_day[day_key][row.dimension] = round(row.avg_score, 3)

    return sorted(by_day.values(), key=lambda r: r["date"])


async def get_radar_data(session: AsyncSession, project: str, days: int = 30) -> dict:
    """Current-state snapshot: average score per ALL 5 dimensions (including
    safety) over a trailing window -- one point per axis on the radar."""
    rows = (
        await session.execute(
            text(
                """
                SELECT s.dimension, AVG(s.score) AS avg_score, COUNT(*) AS n
                FROM scores s
                JOIN traces t ON t.id = s.trace_id AND t.created_at = s.trace_created_at
                WHERE t.project = :project
                  AND s.created_at >= now() - (:days || ' days')::interval
                GROUP BY s.dimension
                """
            ),
            {"project": project, "days": days},
        )
    ).all()

    scores = {dim: None for dim in ALL_DIMENSIONS}
    sample_sizes = {dim: 0 for dim in ALL_DIMENSIONS}
    for row in rows:
        if row.dimension in scores:
            scores[row.dimension] = round(row.avg_score, 3)
            sample_sizes[row.dimension] = row.n

    return {"scores": scores, "sample_sizes": sample_sizes}


async def get_flagged_traces(
    session: AsyncSession, project: str, threshold: float = 0.7, limit: int = 50
) -> list[dict]:
    """Traces with at least one dimension scoring below `threshold` -- a
    general 'needs attention' view. Naturally includes safety violations
    too, since safety scores live in the same `scores` table as the rest."""
    rows = (
        await session.execute(
            text(
                """
                SELECT DISTINCT t.id, t.created_at, t.prompt, t.response, t.model
                FROM traces t
                JOIN scores s ON s.trace_id = t.id AND s.trace_created_at = t.created_at
                WHERE t.project = :project
                  AND s.score < :threshold
                ORDER BY t.created_at DESC
                LIMIT :limit
                """
            ),
            {"project": project, "threshold": threshold, "limit": limit},
        )
    ).all()

    trace_ids = [row.id for row in rows]
    scores_by_trace: dict[str, list] = {}
    if trace_ids:
        score_rows = (
            await session.execute(
                text("SELECT trace_id, dimension, score FROM scores WHERE trace_id = ANY(:trace_ids)"),
                {"trace_ids": trace_ids},
            )
        ).all()
        for sr in score_rows:
            scores_by_trace.setdefault(str(sr.trace_id), []).append(
                {"dimension": sr.dimension, "score": sr.score}
            )

    return [
        {
            "id": str(row.id),
            "created_at": row.created_at.isoformat(),
            "prompt": row.prompt,
            "response": row.response,
            "model": row.model,
            "scores": scores_by_trace.get(str(row.id), []),
        }
        for row in rows
    ]


async def get_model_comparison(session: AsyncSession, project: str, days: int = 30) -> list[dict]:
    """Average score per dimension, grouped by model -- e.g. comparing a
    cheaper model's quality trade-off against a stronger one on the same
    project. (Prompt-template comparison deliberately not included -- the
    schema has no prompt-versioning concept yet, only raw prompt text.)"""
    rows = (
        await session.execute(
            text(
                """
                SELECT t.model, s.dimension, AVG(s.score) AS avg_score, COUNT(*) AS n
                FROM scores s
                JOIN traces t ON t.id = s.trace_id AND t.created_at = s.trace_created_at
                WHERE t.project = :project
                  AND s.created_at >= now() - (:days || ' days')::interval
                GROUP BY t.model, s.dimension
                """
            ),
            {"project": project, "days": days},
        )
    ).all()

    by_model: dict[str, dict] = {}
    for row in rows:
        by_model.setdefault(row.model, {"model": row.model})
        by_model[row.model][row.dimension] = round(row.avg_score, 3)

    return list(by_model.values())