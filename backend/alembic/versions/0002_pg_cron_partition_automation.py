"""automate future partition creation via pg_cron

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-08

"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Idempotent: ensures partitions exist for the current month + 2 months
    # ahead, for both traces and scores. Safe to call repeatedly — skips any
    # partition that already exists. The 2-month buffer means even a missed
    # cron run doesn't cause rows to fall into the DEFAULT partition.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION ensure_future_partitions() RETURNS void AS $$
        DECLARE
            tbl text;
            i int;
            start_date date;
            end_date date;
            partition_name text;
        BEGIN
            FOREACH tbl IN ARRAY ARRAY['traces', 'scores'] LOOP
                FOR i IN 0..2 LOOP
                    start_date := (date_trunc('month', now()) + (i || ' months')::interval)::date;
                    end_date := (start_date + interval '1 month')::date;
                    partition_name := tbl || '_y' || to_char(start_date, 'YYYY') || 'm' || to_char(start_date, 'MM');
                    IF NOT EXISTS (SELECT 1 FROM pg_class WHERE relname = partition_name) THEN
                        EXECUTE format(
                            'CREATE TABLE %I PARTITION OF %I FOR VALUES FROM (%L) TO (%L);',
                            partition_name, tbl, start_date, end_date
                        );
                        RAISE NOTICE 'Created partition %', partition_name;
                    END IF;
                END LOOP;
            END LOOP;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    # Run once immediately at migration time (covers the case where this
    # migration runs months after 0001's hardcoded initial partitions), then
    # scheduled monthly, 03:00 on the 1st.
    op.execute("SELECT ensure_future_partitions();")
    op.execute(
        "SELECT cron.schedule('ensure-partitions-monthly', '0 3 1 * *', "
        "'SELECT ensure_future_partitions();');"
    )


def downgrade() -> None:
    op.execute("SELECT cron.unschedule('ensure-partitions-monthly');")
    op.execute("DROP FUNCTION IF EXISTS ensure_future_partitions();")
