import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DocumentIndexingStatusRead(BaseModel):
    document_id: uuid.UUID
    extraction_status: str
    indexing_status: str
    indexing_error: str | None = None
    indexed_at: datetime | None = None
    chunk_count: int = 0
    embedding_model: str | None = None
    embedding_version: str | None = None
    chunking_version: str | None = None


class DocumentChunkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    document_id: uuid.UUID
    segment_id: uuid.UUID
    chunk_index: int
    start_page: int
    end_page: int
    page_numbers: list[int] = Field(default_factory=list)
    doc_type: str
    chunk_text: str
    token_count: int
    content_hash: str
    chunking_version: str
    embedding_model: str
    embedding_version: str
    metadata_snapshot: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class SemanticSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=25)
    min_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    document_ids: list[uuid.UUID] | None = None
    doc_type: str | None = None
    doc_identifier: str | None = None
    organization: str | None = None
    vendor_name: str | None = None
    manufacturer: str | None = None


class RetrievedChunkRead(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    segment_id: uuid.UUID
    document_title: str | None = None
    doc_identifier: str | None = None
    doc_type: str
    start_page: int
    end_page: int
    page_numbers: list[int] = Field(default_factory=list)
    text: str
    similarity_score: float
    cosine_distance: float
    metadata: dict[str, Any] = Field(default_factory=dict)
    embedding_model: str
    embedding_version: str


class SemanticSearchResponse(BaseModel):
    workspace_id: uuid.UUID
    query: str
    results: list[RetrievedChunkRead]
    total: int
    retrieval_latency_ms: float
    embedding_model: str
    embedding_version: str
    similarity_note: str = (
        "similarity_score = 1 - cosine_distance over L2-normalized 384-dim embeddings; "
        "configurable thresholds are empirical retrieval filters, not absolute confidence scores."
    )


class RAGQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    min_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    document_ids: list[uuid.UUID] | None = None
    doc_type: str | None = None
    doc_identifier: str | None = None
    organization: str | None = None
    vendor_name: str | None = None
    manufacturer: str | None = None


class RAGCitationRead(BaseModel):
    citation_id: uuid.UUID | None = None
    chunk_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    segment_id: uuid.UUID | None = None
    document_title: str | None = None
    doc_identifier: str | None = None
    start_page: int | None = None
    end_page: int | None = None
    page_numbers: list[int] = Field(default_factory=list)
    supporting_excerpt: str = ""
    verification_status: Literal["valid_reference", "rejected_invalid_citation"]
    verification_note: str = (
        "Structural citation reference verified against retrieved workspace chunk; "
        "semantic claim support is evaluated separately."
    )


class RAGQueryResponse(BaseModel):
    query_id: uuid.UUID
    conversation_id: uuid.UUID
    workspace_id: uuid.UUID
    question: str
    answer: str
    answer_status: Literal["answered", "insufficient_evidence", "error"]
    citations: list[RAGCitationRead] = Field(default_factory=list)
    retrieved_sources: list[RetrievedChunkRead] = Field(default_factory=list)
    retrieval_latency_ms: float
    generation_latency_ms: float
    embedding_model: str
    embedding_version: str
    llm_provider: str | None = None
    llm_model: str | None = None
    token_usage: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Generated answers synthesize retrieved synthetic/regulatory excerpts and are NOT "
        "legally authoritative compliance determinations."
    )
    created_at: datetime


class RetrievalEvaluationRequest(BaseModel):
    top_k: int = Field(default=5, ge=1, le=20)
    min_similarity: float | None = Field(default=0.0, ge=0.0, le=1.0)
    dataset_path: str | None = None
    include_generation: bool = False


class RetrievalEvalItemResult(BaseModel):
    question_id: str
    category: str
    question: str
    expected_doc_filenames: list[str] = Field(default_factory=list)
    expected_pages: list[int] = Field(default_factory=list)
    retrieved_doc_filenames: list[str] = Field(default_factory=list)
    retrieved_pages: list[int] = Field(default_factory=list)
    recall_at_k: float | None = None
    precision_at_k: float | None = None
    mrr: float | None = None
    retrieval_latency_ms: float
    workspace_isolated: bool = True
    generation_status: str | None = None
    citation_validity_rate: float | None = None
    notes: str | None = None


class RetrievalEvaluationRunRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID | None = None
    suite: str
    dataset_version: str
    config_snapshot: dict[str, Any]
    summary_metrics: dict[str, Any]
    status: str
    created_at: datetime
    items: list[RetrievalEvalItemResult] = Field(default_factory=list)
