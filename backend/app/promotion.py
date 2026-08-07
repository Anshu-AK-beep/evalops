"""
Batch promotion of low-scoring production traces into test_cases, for the 4
averaged dimensions (safety uses its own immediate-promotion path from Phase
2 -- see app/safety_gate.py). Deduplicated via pgvector cosine-distance
similarity against existing test_cases for the same project+dimension, so a
recurring failure doesn't bloat the suite with near-identical rows.

Runs on a rolling window (not an exhaustive historical scan) -- a trace that
fails and is never caught within the window simply isn't reconsidered later.
Acceptable for a periodic "catch recent regressions" job; a full backfill
would be a different, deliberately separate tool.
"""
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.embeddings import compute_embedding, embedding_text_for_test_case
from app.models import TestCase

logger = logging.getLogger(__name__)

# Distinct from the dashboard's 0.7 "flagged" threshold (Phase 3) -- that's
# an exploratory "worth a look" bar. This is a stricter "clearly a failure,
# worth a permanent regression test" bar, since every promotion is
# permanent, and a suite full of borderline cases becomes noise.
FAILURE_THRESHOLD = 0.5

# Cosine distance, not similarity -- pgvector's <=> operator returns
# distance (0 = identical, 2 = opposite for normalized vectors). 0.05
# roughly corresponds to ~95% cosine similarity.
DEDUP_DISTANCE_THRESHOLD = 0.05

AVERAGED_DIMENSIONS = ["faithfulness", "hallucination", "relevance", "task_completion"]


async def find_promotion_candidates(
    session: AsyncSession, hours: int = 24, threshold: float = FAILURE_THRESHOLD
) -> list[dict]:
    """Traces scored below `threshold` on any averaged dimension within the
    last `hours`, that don't already have a test_case referencing them for
    that specific dimension (so re-running this job doesn't reconsider
    traces it already made a decision about)."""
    rows = (
        await session.execute(
            text(
                """
                SELECT t.id AS trace_id, t.created_at AS trace_created_at, t.project,
                       t.prompt, t.context, t.response, s.dimension, s.score
                FROM scores s
                JOIN traces t ON t.id = s.trace_id AND t.created_at = s.trace_created_at
                WHERE s.dimension = ANY(:dimensions)
                  AND s.score < :threshold
                  AND s.created_at >= now() - (:hours || ' hours')::interval
                  AND NOT EXISTS (
                      SELECT 1 FROM test_cases tc
                      WHERE tc.source_trace_id = t.id AND tc.dimension = s.dimension
                  )
                ORDER BY s.created_at
                """
            ),
            {"dimensions": AVERAGED_DIMENSIONS, "threshold": threshold, "hours": hours},
        )
    ).all()

    return [dict(row._mapping) for row in rows]


async def is_duplicate(
    session: AsyncSession, project: str, dimension: str, embedding: list[float]
) -> bool:
    """True if an existing active test_case for this project+dimension is
    within DEDUP_DISTANCE_THRESHOLD cosine distance of the candidate."""
    result = (
        await session.execute(
            text(
                """
                SELECT id, embedding <=> CAST(:embedding AS vector) AS distance
                FROM test_cases
                WHERE project = :project
                  AND dimension = :dimension
                  AND status = 'active'
                  AND embedding IS NOT NULL
                ORDER BY distance ASC
                LIMIT 1
                """
            ),
            {"embedding": embedding, "project": project, "dimension": dimension},
        )
    ).one_or_none()

    return result is not None and result.distance < DEDUP_DISTANCE_THRESHOLD


async def promote_failures(session: AsyncSession, hours: int = 24) -> dict:
    """Finds candidates, dedups each via embedding similarity, promotes the
    non-duplicates into test_cases. Returns counts for logging/reporting."""
    candidates = await find_promotion_candidates(session, hours=hours)

    promoted, skipped_duplicate, errors = 0, 0, 0

    for candidate in candidates:
        try:
            text_to_embed = embedding_text_for_test_case(candidate["prompt"], candidate["response"])
            embedding = compute_embedding(text_to_embed)

            if await is_duplicate(session, candidate["project"], candidate["dimension"], embedding):
                skipped_duplicate += 1
                continue

            test_case = TestCase(
                project=candidate["project"],
                source_trace_id=candidate["trace_id"],
                source_trace_created_at=candidate["trace_created_at"],
                dimension=candidate["dimension"],
                prompt=candidate["prompt"],
                context=candidate["context"],
                response=candidate["response"],
                embedding=embedding,
                origin="production_failure",
                human_label=None,
                human_notes=f"Auto-promoted: {candidate['dimension']} score={candidate['score']:.3f}",
                status="active",
            )
            session.add(test_case)
            promoted += 1
        except Exception as e:
            logger.warning(
                "Failed to process promotion candidate trace_id=%s dimension=%s: %s",
                candidate["trace_id"], candidate["dimension"], e,
            )
            errors += 1

    await session.commit()

    logger.info(
        "Promotion run complete: %d candidates, %d promoted, %d deduped, %d errors",
        len(candidates), promoted, skipped_duplicate, errors,
    )

    return {
        "candidates": len(candidates),
        "promoted": promoted,
        "skipped_duplicate": skipped_duplicate,
        "errors": errors,
    }