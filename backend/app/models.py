"""
ORM models for querying/inserting.

IMPORTANT: these tables are partitioned (RANGE on created_at), which SQLAlchemy's
Base.metadata.create_all() does not manage correctly (it can create the parent
table but won't create partitions). DDL authority lives entirely in the Alembic
migrations under alembic/versions/ — these classes are for query building only,
never call Base.metadata.create_all() for Trace or Score.
"""
import uuid
from datetime import datetime

from sqlalchemy import ARRAY, TIMESTAMP, Boolean, ForeignKeyConstraint, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector

EMBEDDING_DIM = 384  # sentence-transformers/all-MiniLM-L6-v2 — must match migration 0003


class Base(DeclarativeBase):
    pass


class Trace(Base):
    __tablename__ = "traces"

    # server_default here just tells SQLAlchemy these are DB-generated (matches
    # the DEFAULT gen_random_uuid()/now() set in the migration DDL) so it fetches
    # the generated values back on flush instead of trying to insert NULL.
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), primary_key=True, server_default=text("now()")
    )

    project: Mapped[str] = mapped_column(String, nullable=False)
    session_id: Mapped[str | None] = mapped_column(String, nullable=True)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    response: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(String, nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scores: Mapped[list["Score"]] = relationship("Score", back_populates="trace", cascade="all, delete-orphan")


class Score(Base):
    __tablename__ = "scores"
    __table_args__ = (
        ForeignKeyConstraint(
            ["trace_id", "trace_created_at"],
            ["traces.id", "traces.created_at"],
            name="scores_trace_fk",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), primary_key=True, server_default=text("now()")
    )

    trace_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    # Denormalized copy of the parent trace's partition key — required because a FK
    # into a partitioned table must reference the full unique key of the parent,
    # not just trace_id alone. See migration 0001 for the full explanation.
    trace_created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)

    dimension: Mapped[str] = mapped_column(String, nullable=False)
    score: Mapped[float] = mapped_column(nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    judge_model: Mapped[str] = mapped_column(String, nullable=False)
    trace: Mapped["Trace"] = relationship("Trace", back_populates="scores")


class TestCase(Base):
    __tablename__ = "test_cases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_trace_id", "source_trace_created_at"],
            ["traces.id", "traces.created_at"],
            name="test_cases_source_trace_fk",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    project: Mapped[str] = mapped_column(String, nullable=False)
    source_trace_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    source_trace_created_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    dimension: Mapped[str] = mapped_column(String, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    response: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)
    origin: Mapped[str] = mapped_column(String, nullable=False)
    human_label: Mapped[float | None] = mapped_column(nullable=True)
    human_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, server_default="active")
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class DriftBaseline(Base):
    __tablename__ = "drift_baselines"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    project: Mapped[str] = mapped_column(String, nullable=False)
    dimension: Mapped[str] = mapped_column(String, nullable=False)
    baseline_avg: Mapped[float] = mapped_column(nullable=False)
    baseline_stddev: Mapped[float] = mapped_column(nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False)
    window_start: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class GoldenBaseline(Base):
    __tablename__ = "golden_baselines"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    project: Mapped[str] = mapped_column(String, nullable=False)
    prompt_version: Mapped[str] = mapped_column(String, nullable=False)
    model_version: Mapped[str] = mapped_column(String, nullable=False)
    dimension: Mapped[str] = mapped_column(String, nullable=False)
    baseline_avg: Mapped[float] = mapped_column(nullable=False)
    baseline_stddev: Mapped[float] = mapped_column(nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False)
    test_suite_snapshot_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class SafetyAlert(Base):
    __tablename__ = "safety_alerts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["trace_id", "trace_created_at"],
            ["traces.id", "traces.created_at"],
            name="safety_alerts_trace_fk",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    trace_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    trace_created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    score: Mapped[float] = mapped_column(nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    judge_model: Mapped[str] = mapped_column(String, nullable=False)
    acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )