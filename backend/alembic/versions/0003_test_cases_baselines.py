"""create test_cases, drift_baselines, golden_baselines

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-08

"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

ALL_DIMENSIONS = "'faithfulness', 'hallucination', 'relevance', 'task_completion', 'safety'"
# safety is a gate, not an averaged trend (per briefing) — excluded from the two
# baseline tables, which only make sense for dimensions that get averaged.
TREND_DIMENSIONS = "'faithfulness', 'hallucination', 'relevance', 'task_completion'"

# sentence-transformers/all-MiniLM-L6-v2 — local, free, no external API calls
# needed for dedup embeddings, keeping the self-hostable story intact and not
# adding a second rate-limited API dependency alongside the Groq judge calls.
EMBEDDING_DIM = 384


def upgrade() -> None:
    # --- test_cases ----------------------------------------------------------
    # Not partitioned (this table grows from failures/calibration, not raw
    # traffic — no time-series scale concern here). source_trace_created_at is
    # the same denormalization pattern as scores.trace_created_at: needed
    # because traces is partitioned, so FKs into it must reference its full
    # (id, created_at) key. Both are nullable since calibration/manual-origin
    # rows have no source trace at all.
    op.execute(
        f"""
        CREATE TABLE test_cases (
            id UUID NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
            project TEXT NOT NULL,
            source_trace_id UUID,
            source_trace_created_at TIMESTAMPTZ,
            dimension TEXT NOT NULL,
            prompt TEXT NOT NULL,
            context TEXT[],
            response TEXT NOT NULL,
            embedding vector({EMBEDDING_DIM}),
            origin TEXT NOT NULL,
            human_label DOUBLE PRECISION,
            human_notes TEXT,
            status TEXT NOT NULL DEFAULT 'active',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT test_cases_dimension_check CHECK (dimension IN ({ALL_DIMENSIONS})),
            CONSTRAINT test_cases_origin_check CHECK (origin IN ('production_failure', 'calibration', 'manual')),
            CONSTRAINT test_cases_status_check CHECK (status IN ('active', 'resolved', 'pruned')),
            CONSTRAINT test_cases_human_label_range_check CHECK (
                human_label IS NULL OR (human_label >= 0.0 AND human_label <= 1.0)
            ),
            CONSTRAINT test_cases_source_trace_fk FOREIGN KEY (source_trace_id, source_trace_created_at)
                REFERENCES traces (id, created_at)
        );
        """
    )
    op.execute("CREATE INDEX test_cases_project_dim_status_idx ON test_cases (project, dimension, status);")
    op.execute("CREATE INDEX test_cases_origin_idx ON test_cases (origin);")
    # DEFERRED: no vector similarity index (ivfflat/hnsw) yet — embeddings are
    # mostly NULL until Phase 4 actually computes them for dedup, and building
    # an index over a near-empty/sparse column now is premature. Add in the
    # Phase 4 migration once embeddings are actually being written.

    # --- drift_baselines (rolling, production monitoring) --------------------
    op.execute(
        f"""
        CREATE TABLE drift_baselines (
            id UUID NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
            project TEXT NOT NULL,
            dimension TEXT NOT NULL,
            baseline_avg DOUBLE PRECISION NOT NULL,
            baseline_stddev DOUBLE PRECISION NOT NULL,
            sample_size INTEGER NOT NULL,
            window_start TIMESTAMPTZ NOT NULL,
            window_end TIMESTAMPTZ NOT NULL,
            computed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT drift_baselines_dimension_check CHECK (dimension IN ({TREND_DIMENSIONS})),
            CONSTRAINT drift_baselines_sample_size_check CHECK (sample_size > 0),
            CONSTRAINT drift_baselines_window_check CHECK (window_end > window_start)
        );
        """
    )
    op.execute(
        "CREATE INDEX drift_baselines_project_dim_idx ON drift_baselines (project, dimension, computed_at DESC);"
    )

    # --- golden_baselines (fixed, CI/CD comparison) ---------------------------
    op.execute(
        f"""
        CREATE TABLE golden_baselines (
            id UUID NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
            project TEXT NOT NULL,
            prompt_version TEXT NOT NULL,
            model_version TEXT NOT NULL,
            dimension TEXT NOT NULL,
            baseline_avg DOUBLE PRECISION NOT NULL,
            baseline_stddev DOUBLE PRECISION NOT NULL,
            sample_size INTEGER NOT NULL,
            test_suite_snapshot_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            is_active BOOLEAN NOT NULL DEFAULT true,
            CONSTRAINT golden_baselines_dimension_check CHECK (dimension IN ({TREND_DIMENSIONS})),
            CONSTRAINT golden_baselines_sample_size_check CHECK (sample_size > 0)
        );
        """
    )
    # Only one active golden baseline per (project, dimension) at a time —
    # otherwise the CI gate has no unambiguous baseline to compare against.
    # Publishing a new golden baseline means flipping the old one's is_active
    # to false first, not just inserting a new row.
    op.execute(
        "CREATE UNIQUE INDEX golden_baselines_one_active_idx ON golden_baselines (project, dimension) "
        "WHERE is_active;"
    )
    op.execute(
        "CREATE INDEX golden_baselines_project_dim_idx ON golden_baselines (project, dimension, created_at DESC);"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS golden_baselines CASCADE;")
    op.execute("DROP TABLE IF EXISTS drift_baselines CASCADE;")
    op.execute("DROP TABLE IF EXISTS test_cases CASCADE;")
