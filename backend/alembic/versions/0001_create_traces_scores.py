"""create partitioned traces and scores tables

Revision ID: 0001
Revises:
Create Date: 2026-07-08

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- traces ------------------------------------------------------------
    # PK is (id, created_at), not just id: Postgres requires every unique index
    # on a partitioned table to include the partition key column.
    op.execute(
        """
        CREATE TABLE traces (
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            project TEXT NOT NULL,
            session_id TEXT,
            prompt TEXT NOT NULL,
            context TEXT[],
            response TEXT NOT NULL,
            model TEXT NOT NULL,
            latency_ms INTEGER,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id, created_at)
        ) PARTITION BY RANGE (created_at);
        """
    )
    op.execute("CREATE INDEX traces_created_at_brin_idx ON traces USING BRIN (created_at);")
    op.execute("CREATE INDEX traces_project_idx ON traces (project);")

    # --- scores --------------------------------------------------------------
    # trace_created_at is a denormalized copy of the parent trace's partition key.
    # Required for the composite FK below — a FK into a partitioned table must
    # reference the parent's actual unique key (id, created_at), not id alone.
    # The app is responsible for setting trace_created_at = the trace's created_at
    # whenever it inserts a score (see app/models.py docstring).
    op.execute(
        """
        CREATE TABLE scores (
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            trace_id UUID NOT NULL,
            trace_created_at TIMESTAMPTZ NOT NULL,
            dimension TEXT NOT NULL,
            score DOUBLE PRECISION NOT NULL,
            reason TEXT,
            judge_model TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id, created_at),
            CONSTRAINT scores_dimension_check CHECK (
                dimension IN ('faithfulness', 'hallucination', 'relevance', 'task_completion', 'safety')
            ),
            CONSTRAINT scores_score_range_check CHECK (score >= 0.0 AND score <= 1.0),
            CONSTRAINT scores_trace_fk FOREIGN KEY (trace_id, trace_created_at)
                REFERENCES traces (id, created_at)
        ) PARTITION BY RANGE (created_at);
        """
    )
    op.execute("CREATE INDEX scores_created_at_brin_idx ON scores USING BRIN (created_at);")
    op.execute("CREATE INDEX scores_trace_id_idx ON scores (trace_id);")
    op.execute("CREATE INDEX scores_dimension_idx ON scores (dimension);")

    # --- initial partitions --------------------------------------------------
    # Covers the current build window (Jul-Sep 2026) plus a DEFAULT catch-all so
    # inserts never hard-fail if a dated partition is missing. Rows that land in
    # DEFAULT need manual migration into a real partition later.
    #
    # DEFERRED: no automated job yet creates future partitions (e.g. Oct 2026+).
    # Needs a scheduled task (pg_cron, or an app-level startup check) before this
    # goes anywhere near production — flagging so it isn't forgotten, same as the
    # briefing's Phase 2 safety-promotion deferral.
    for table in ("traces", "scores"):
        op.execute(
            f"CREATE TABLE {table}_y2026m07 PARTITION OF {table} "
            f"FOR VALUES FROM ('2026-07-01') TO ('2026-08-01');"
        )
        op.execute(
            f"CREATE TABLE {table}_y2026m08 PARTITION OF {table} "
            f"FOR VALUES FROM ('2026-08-01') TO ('2026-09-01');"
        )
        op.execute(
            f"CREATE TABLE {table}_y2026m09 PARTITION OF {table} "
            f"FOR VALUES FROM ('2026-09-01') TO ('2026-10-01');"
        )
        op.execute(f"CREATE TABLE {table}_default PARTITION OF {table} DEFAULT;")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS scores CASCADE;")
    op.execute("DROP TABLE IF EXISTS traces CASCADE;")
