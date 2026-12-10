import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import (
    JSONType,
    TSVectorType,
    Vector384Type,
    default_dict,
    default_list,
    utc_now,
)


class DocumentChunk(Base):
    """Canonical chunk storage combining text, metadata, vector(384), and FTS tsvector."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "segment_id",
            "chunk_index",
            name="uq_document_chunks_doc_seg_idx",
        ),
        Index("ix_document_chunks_ws_doc", "workspace_id", "document_id"),
        Index("ix_document_chunks_ws_doctype", "workspace_id", "doc_type"),
        Index("ix_document_chunks_search_tsv", "search_tsv", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    segment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("document_segments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    start_page: Mapped[int] = mapped_column(Integer, nullable=False)
    end_page: Mapped[int] = mapped_column(Integer, nullable=False)
    page_numbers: Mapped[list[int]] = mapped_column(JSONType, nullable=False, default=default_list)
    doc_type: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    chunking_version: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(128), nullable=False)
    embedding_version: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=default_dict
    )
    embedding: Mapped[list[float]] = mapped_column(Vector384Type, nullable=False)
    search_tsv: Mapped[str | None] = mapped_column(TSVectorType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class Conversation(Base):
    """Logical query session scoped to a workspace (single-turn in Phase 2)."""

    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    metadata_filters: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=default_dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at.asc()"
    )


class Message(Base):
    """Persisted RAG question or answer record with retrieval & generation metadata."""

    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(24), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    answer_status: Mapped[str] = mapped_column(String(32), nullable=False, default="answered")
    structured_response: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=default_dict
    )
    retrieved_chunk_ids: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=default_list
    )
    retrieval_config: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=default_dict
    )
    embedding_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    embedding_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    llm_provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    retrieval_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    generation_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    token_usage: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=default_dict
    )
    verification_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=default_dict
    )
    original_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
    citations: Mapped[list["Citation"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )
    retrieval_trace: Mapped["RetrievalTrace | None"] = relationship(
        back_populates="message", cascade="all, delete-orphan", uselist=False
    )


class Citation(Base):
    """Persisted structural & semantic citation linking a generated answer to a workspace chunk."""

    __tablename__ = "citations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    message_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    segment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("document_segments.id", ondelete="SET NULL"), nullable=True
    )
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("document_chunks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    start_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quote: Mapped[str] = mapped_column(Text, nullable=False, default="")
    verification_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="valid_reference"
    )
    claim_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    semantic_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="verification_unavailable"
    )
    semantic_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    deterministic_checks: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=default_dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    message: Mapped["Message"] = relationship(back_populates="citations")


class RetrievalTrace(Base):
    """Structured observability record for retrieval stages, ranking transitions, and latencies."""

    __tablename__ = "retrieval_traces"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("messages.id", ondelete="CASCADE"), nullable=True, unique=True, index=True
    )
    strategy: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    applied_filters: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=default_dict
    )
    inferred_filters: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=default_dict
    )
    stage_latencies: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=default_dict
    )
    candidate_counts: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=default_dict
    )
    model_versions: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=default_dict
    )
    ranking_comparison: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=default_list
    )
    excluded_candidates: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=default_list
    )
    fallback_used: Mapped[bool] = mapped_column(default=False, nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=default_list)
    errors: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=default_list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    message: Mapped["Message | None"] = relationship(back_populates="retrieval_trace")
