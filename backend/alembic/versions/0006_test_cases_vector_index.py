"""add HNSW vector index on test_cases.embedding

Revision ID: 0006
Revises: 0005
Create Date: 2026-08-01

"""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Deferred since migration 0003 (Phase 1): building this when embeddings
    # were still all NULL would have indexed nothing. Phase 4 is when
    # embeddings actually start getting computed (app/embeddings.py), so the
    # index earns its keep now.
    #
    # HNSW over IVFFlat: HNSW doesn't need a training/list-count step tied to
    # existing row count (IVFFlat's list count should scale with table size,
    # awkward when the table starts near-empty and grows over time). Cosine
    # ops since embeddings are stored normalized (see app/embeddings.py).
    op.execute(
        "CREATE INDEX test_cases_embedding_hnsw_idx ON test_cases "
        "USING hnsw (embedding vector_cosine_ops);"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS test_cases_embedding_hnsw_idx;")