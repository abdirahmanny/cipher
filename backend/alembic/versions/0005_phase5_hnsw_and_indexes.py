"""Phase 5 pgvector HNSW approximate vector index & JSONB metadata expression indexes.

Revision ID: 0005_phase5_hnsw_and_indexes
Revises: 0004_phase4_auth_rbac_audit
Create Date: 2026-12-10
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005_phase5_hnsw_and_indexes"
down_revision: str | None = "0004_phase4_auth_rbac_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # HNSW cosine index for benchmark comparison against exact cosine sequential scan.
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw
            ON document_chunks
            USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 64)
            """
        )
        # Expression index accelerating exact metadata doc_identifier filtering per workspace.
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS ix_document_chunks_ws_doc_id_expr
            ON document_chunks (workspace_id, ((metadata_snapshot->>'doc_identifier')))
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_document_chunks_ws_doc_id_expr")
        op.execute("DROP INDEX IF EXISTS ix_document_chunks_embedding_hnsw")
