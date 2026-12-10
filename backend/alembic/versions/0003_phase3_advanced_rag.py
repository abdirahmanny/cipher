"""Phase 3 advanced RAG: retrieval_traces, claim verification columns, weighted FTS backfill.

Revision ID: 0003_phase3_advanced_rag
Revises: 0002_phase2_rag
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase3_advanced_rag"
down_revision: str | None = "0002_phase2_rag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

json_type = postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("verification_summary", json_type, nullable=False, server_default="{}"),
    )
    op.add_column("messages", sa.Column("original_answer", sa.Text(), nullable=True))

    op.add_column("citations", sa.Column("claim_text", sa.Text(), nullable=True))
    op.add_column(
        "citations",
        sa.Column(
            "semantic_status",
            sa.String(length=40),
            nullable=False,
            server_default="verification_unavailable",
        ),
    )
    op.add_column("citations", sa.Column("semantic_explanation", sa.Text(), nullable=True))
    op.add_column(
        "citations",
        sa.Column("deterministic_checks", json_type, nullable=False, server_default="{}"),
    )

    op.create_table(
        "retrieval_traces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=True),
        sa.Column("strategy", sa.String(length=32), nullable=False),
        sa.Column("applied_filters", json_type, nullable=False),
        sa.Column("inferred_filters", json_type, nullable=False),
        sa.Column("stage_latencies", json_type, nullable=False),
        sa.Column("candidate_counts", json_type, nullable=False),
        sa.Column("model_versions", json_type, nullable=False),
        sa.Column("ranking_comparison", json_type, nullable=False),
        sa.Column("excluded_candidates", json_type, nullable=False),
        sa.Column("fallback_used", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("warnings", json_type, nullable=False),
        sa.Column("errors", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("message_id"),
    )
    op.create_index("ix_retrieval_traces_workspace_id", "retrieval_traces", ["workspace_id"])
    op.create_index("ix_retrieval_traces_message_id", "retrieval_traces", ["message_id"])
    op.create_index("ix_retrieval_traces_strategy", "retrieval_traces", ["strategy"])

    # Backfill existing PostgreSQL document_chunks search_tsv with weighted simple + english tokens
    # so identifiers/abbreviations (weight A/D) and stemmed regulatory terms (weight B/C) both match.
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            """
            UPDATE document_chunks
            SET search_tsv =
                setweight(to_tsvector('simple', coalesce(metadata_snapshot->>'doc_identifier', '') || ' ' || coalesce(metadata_snapshot->>'revision_number', '')), 'A') ||
                setweight(to_tsvector('english', coalesce(metadata_snapshot->>'title', '') || ' ' || coalesce(metadata_snapshot->>'organization', '') || ' ' || coalesce(metadata_snapshot->>'vendor_name', '') || ' ' || coalesce(metadata_snapshot->>'manufacturer', '')), 'B') ||
                setweight(to_tsvector('english', coalesce(chunk_text, '')), 'C') ||
                setweight(to_tsvector('simple', coalesce(chunk_text, '')), 'D')
            """
        )


def downgrade() -> None:
    op.drop_table("retrieval_traces")
    op.drop_column("citations", "deterministic_checks")
    op.drop_column("citations", "semantic_explanation")
    op.drop_column("citations", "semantic_status")
    op.drop_column("citations", "claim_text")
    op.drop_column("messages", "original_answer")
    op.drop_column("messages", "verification_summary")
