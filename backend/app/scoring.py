"""
Scoring logic for the 4 averaged/rolling dimensions (faithfulness,
hallucination, relevance, task_completion). Safety is deliberately excluded
here and handled by app/safety_gate.py instead -- it's a gate, not a trend,
per the briefing, and needs different treatment (floor check, immediate
alerting) rather than just being stored and averaged like these four.
"""
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.judge.client import RateLimitedGroqClient
from app.judge.runner import score_dimension
from app.models import Score, Trace

logger = logging.getLogger(__name__)

AVERAGED_DIMENSIONS = ["faithfulness", "hallucination", "relevance", "task_completion"]


async def score_trace(
    session: AsyncSession,
    client: RateLimitedGroqClient,
    trace: Trace,
    dimensions: list[str] = AVERAGED_DIMENSIONS,
) -> tuple[list[Score], dict[str, str]]:
    """Scores a trace across the given dimensions, adds Score rows to the
    session (caller commits). A failure on one dimension does not stop the
    others or invalidate the trace — returns (scores_created, errors_by_dimension)
    so the caller can report partial failures without losing the whole trace."""
    scores: list[Score] = []
    errors: dict[str, str] = {}

    for dimension in dimensions:
        try:
            result = await score_dimension(client, dimension, trace.prompt, trace.context, trace.response)
        except Exception as e:
            logger.warning("Judge call failed for dimension=%s trace_id=%s: %s", dimension, trace.id, e)
            errors[dimension] = str(e)
            continue

        score = Score(
            trace_id=trace.id,
            trace_created_at=trace.created_at,
            dimension=dimension,
            score=result["score"],
            reason=result.get("reasoning"),
            judge_model=settings.groq_model,
        )
        session.add(score)
        scores.append(score)

    return scores, errors