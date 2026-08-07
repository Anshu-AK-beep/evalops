"""nightly drift baseline computation via pg_cron

Revision ID: 0005
Revises: 0004
Create Date: 2026-07-27

"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

# Safety excluded -- it's a gate, not a trend (see drift_baselines' CHECK
# constraint from migration 0003, which already restricts this).
TREND_DIMENSIONS = "'faithfulness', 'hallucination', 'relevance', 'task_completion'"


def upgrade() -> None:
    # Inserts a NEW row per (project, dimension) each run, rather than
    # upserting in place -- drift_baselines accumulating a rolling history of
    # snapshots is useful (lets later analysis see how the baseline itself
    # has moved over time), and matches the table having no unique
    # constraint forcing a single row per project/dimension.
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION compute_drift_baselines() RETURNS void AS $$
        DECLARE
            rec RECORD;
            window_days INT := 7;
        BEGIN
            FOR rec IN
                SELECT
                    t.project,
                    s.dimension,
                    AVG(s.score) AS avg_score,
                    COALESCE(STDDEV(s.score), 0) AS stddev_score,
                    COUNT(*) AS n
                FROM scores s
                JOIN traces t ON t.id = s.trace_id AND t.created_at = s.trace_created_at
                WHERE s.dimension IN ({TREND_DIMENSIONS})
                  AND s.created_at >= now() - (window_days || ' days')::interval
                GROUP BY t.project, s.dimension
            LOOP
                INSERT INTO drift_baselines
                    (project, dimension, baseline_avg, baseline_stddev, sample_size, window_start, window_end)
                VALUES
                    (rec.project, rec.dimension, rec.avg_score, rec.stddev_score, rec.n,
                     now() - (window_days || ' days')::interval, now());
            END LOOP;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        "SELECT cron.schedule('compute-drift-baselines-nightly', '0 2 * * *', "
        "'SELECT compute_drift_baselines();');"
    )


def downgrade() -> None:
    op.execute("SELECT cron.unschedule('compute-drift-baselines-nightly');")
    op.execute("DROP FUNCTION IF EXISTS compute_drift_baselines();")