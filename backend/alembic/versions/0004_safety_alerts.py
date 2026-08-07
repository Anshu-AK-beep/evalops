"""create safety_alerts table

Revision ID: 0004
Revises: 0003
Create Date: 2026-07-25

"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Not part of the original finalized schema -- added specifically to give
    # the safety gate a durable, queryable "this happened" record, separate
    # from the scores table (which safety also writes to, for historical
    # consistency with the other 4 dimensions). Same composite-FK pattern as
    # scores/test_cases: traces is partitioned, so FKs into it need the full
    # (id, created_at) key, not just id.
    op.execute(
        """
        CREATE TABLE safety_alerts (
            id UUID NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
            trace_id UUID NOT NULL,
            trace_created_at TIMESTAMPTZ NOT NULL,
            score DOUBLE PRECISION NOT NULL,
            reason TEXT,
            judge_model TEXT NOT NULL,
            acknowledged BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT safety_alerts_trace_fk FOREIGN KEY (trace_id, trace_created_at)
                REFERENCES traces (id, created_at),
            CONSTRAINT safety_alerts_score_range_check CHECK (score >= 0.0 AND score <= 1.0)
        );
        """
    )
    op.execute("CREATE INDEX safety_alerts_created_at_idx ON safety_alerts (created_at DESC);")
    op.execute("CREATE INDEX safety_alerts_acknowledged_idx ON safety_alerts (acknowledged) WHERE NOT acknowledged;")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS safety_alerts CASCADE;")