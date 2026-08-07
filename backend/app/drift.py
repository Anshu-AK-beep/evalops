"""
Drift detection: compares a recent short window against the latest stored
drift_baselines snapshot (computed nightly via pg_cron -- see migration
0005), using a z-score comparison guarded by a minimum sample size. Rolling
averages alone are noisy on small windows (per the briefing) -- a handful of
unlucky scores in a quiet 24h window shouldn't trigger a false alarm.

Safety is deliberately excluded here -- it's a gate (app/safety_gate.py),
not a trend, and never had rolling baselines to compare against in the
first place (drift_baselines' CHECK constraint already excludes it).
"""
import math
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

DEFAULT_MIN_SAMPLE_SIZE = 10
DEFAULT_Z_THRESHOLD = 2.0  # ~95% confidence for a one-tailed test


@dataclass
class DriftResult:
    project: str
    dimension: str
    status: str  # "no_baseline" | "insufficient_data" | "ok" | "drifted"
    recent_avg: float | None = None
    recent_n: int = 0
    baseline_avg: float | None = None
    baseline_stddev: float | None = None
    baseline_n: int = 0
    z_score: float | None = None

    @property
    def drifted(self) -> bool:
        return self.status == "drifted"


def compute_drift_stats(
    project: str,
    dimension: str,
    recent_avg: float | None,
    recent_n: int,
    baseline_avg: float | None,
    baseline_stddev: float | None,
    baseline_n: int,
    min_sample_size: int = DEFAULT_MIN_SAMPLE_SIZE,
    z_threshold: float = DEFAULT_Z_THRESHOLD,
) -> DriftResult:
    """Pure function, no DB access -- takes already-fetched numbers and
    applies the statistical guard + z-score logic. Only flags DOWNWARD drift
    (quality decline) as "drifted"; an upward shift isn't an operational
    concern in the same way, though the z-score itself is still reported for
    either direction."""
    if baseline_avg is None or baseline_n == 0:
        return DriftResult(project, dimension, "no_baseline")

    if recent_avg is None or recent_n < min_sample_size:
        return DriftResult(
            project, dimension, "insufficient_data",
            recent_avg=recent_avg, recent_n=recent_n,
            baseline_avg=baseline_avg, baseline_stddev=baseline_stddev, baseline_n=baseline_n,
        )

    # Standard error of the mean, using the baseline's stddev as the
    # reference variability and the RECENT window's sample size (we're
    # asking "how surprising is this recent average, given the baseline's
    # historical spread and how many recent samples we have").
    stddev = baseline_stddev if baseline_stddev and baseline_stddev > 0 else 1e-6
    standard_error = stddev / math.sqrt(recent_n)
    z = (recent_avg - baseline_avg) / standard_error

    status = "drifted" if z <= -z_threshold else "ok"

    return DriftResult(
        project, dimension, status,
        recent_avg=recent_avg, recent_n=recent_n,
        baseline_avg=baseline_avg, baseline_stddev=baseline_stddev, baseline_n=baseline_n,
        z_score=z,
    )


async def check_drift(
    session: AsyncSession,
    project: str,
    dimension: str,
    recent_window_hours: int = 24,
    min_sample_size: int = DEFAULT_MIN_SAMPLE_SIZE,
    z_threshold: float = DEFAULT_Z_THRESHOLD,
) -> DriftResult:
    """DB-querying wrapper: fetches the recent-window stats and the latest
    drift_baselines row, then delegates to compute_drift_stats()."""
    recent_row = (
        await session.execute(
            text(
                """
                SELECT AVG(s.score) AS avg_score, COUNT(*) AS n
                FROM scores s
                JOIN traces t ON t.id = s.trace_id AND t.created_at = s.trace_created_at
                WHERE t.project = :project
                  AND s.dimension = :dimension
                  AND s.created_at >= now() - (:hours || ' hours')::interval
                """
            ),
            {"project": project, "dimension": dimension, "hours": recent_window_hours},
        )
    ).one()

    baseline_row = (
        await session.execute(
            text(
                """
                SELECT baseline_avg, baseline_stddev, sample_size
                FROM drift_baselines
                WHERE project = :project AND dimension = :dimension
                ORDER BY computed_at DESC
                LIMIT 1
                """
            ),
            {"project": project, "dimension": dimension},
        )
    ).one_or_none()

    return compute_drift_stats(
        project=project,
        dimension=dimension,
        recent_avg=recent_row.avg_score,
        recent_n=recent_row.n,
        baseline_avg=baseline_row.baseline_avg if baseline_row else None,
        baseline_stddev=baseline_row.baseline_stddev if baseline_row else None,
        baseline_n=baseline_row.sample_size if baseline_row else 0,
        min_sample_size=min_sample_size,
        z_threshold=z_threshold,
    )