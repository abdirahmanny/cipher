import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

RetrievalStrategy = Literal[
    "keyword",
    "vector",
    "metadata_filtered",
    "hybrid_rrf",
    "hybrid_rerank",
    "adaptive",
]

SemanticVerificationStatus = Literal[
    "supported",
    "partially_supported",
    "unsupported",
    "contradicted",
    "insufficient_evidence",
    "verification_unavailable",
]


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


class MetadataFiltersInput(BaseModel):
    document_ids: list[uuid.UUID] | None = None
    doc_type: str | None = None
    doc_identifier: str | None = None
    organization: str | None = None
    vendor_name: str | None = None
    manufacturer: str | None = None
    revision_number: str | None = None
    effective_date_from: date | None = None
    effective_date_to: date | None = None
    expiration_date_from: date | None = None
    expiration_date_to: date | None = None
    compliance_status: Literal[
        "has_findings", "open_findings", "high_severity", "clean"
    ] | None = None


class SemanticSearchRequest(MetadataFiltersInput):
    query: str = Field(min_length=1, max_length=2000)
    strategy: RetrievalStrategy | None = None
    top_k: int = Field(default=5, ge=1, le=25)
    min_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    keyword_candidates: int | None = Field(default=None, ge=1, le=100)
    vector_candidates: int | None = Field(default=None, ge=1, le=100)
    rrf_k: int | None = Field(default=None, ge=1, le=500)
    rerank_candidates: int | None = Field(default=None, ge=1, le=50)
    apply_inferred_filters: bool = False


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
    similarity_score: float = 0.0
    cosine_distance: float | None = None
    keyword_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None
    vector_rank: int | None = None
    keyword_rank: int | None = None
    rrf_rank: int | None = None
    rerank_rank: int | None = None
    retrieval_sources: list[str] = Field(default_factory=list)
    matching_evidence: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    embedding_model: str
    embedding_version: str


class RetrievalTraceRead(BaseModel):
    trace_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None
    workspace_id: uuid.UUID
    strategy: str
    applied_filters: dict[str, Any] = Field(default_factory=dict)
    inferred_filters: dict[str, Any] = Field(default_factory=dict)
    stage_latencies: dict[str, float] = Field(default_factory=dict)
    candidate_counts: dict[str, int] = Field(default_factory=dict)
    model_versions: dict[str, Any] = Field(default_factory=dict)
    ranking_comparison: list[dict[str, Any]] = Field(default_factory=list)
    excluded_candidates: list[dict[str, Any]] = Field(default_factory=list)
    fallback_used: bool = False
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    created_at: datetime | None = None


class SemanticSearchResponse(BaseModel):
    workspace_id: uuid.UUID
    query: str
    strategy: str
    results: list[RetrievedChunkRead]
    total: int
    retrieval_latency_ms: float
    embedding_model: str
    embedding_version: str
    reranker_model: str | None = None
    rerank_fallback_used: bool = False
    trace: RetrievalTraceRead | None = None
    similarity_note: str = (
        "Vector similarity = 1 - cosine_distance over L2-normalized 384-dim embeddings; "
        "RRF and cross-encoder reranker scores are uncalibrated ranking scores, not factual confidence probabilities."
    )


class RAGQueryRequest(MetadataFiltersInput):
    question: str = Field(min_length=1, max_length=2000)
    strategy: RetrievalStrategy | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    min_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    keyword_candidates: int | None = Field(default=None, ge=1, le=100)
    vector_candidates: int | None = Field(default=None, ge=1, le=100)
    rrf_k: int | None = Field(default=None, ge=1, le=500)
    rerank_candidates: int | None = Field(default=None, ge=1, le=50)
    apply_inferred_filters: bool = False
    semantic_verification_mode: Literal["hybrid", "deterministic", "disabled"] | None = None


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
        "Structural citation reference verified against retrieved workspace chunk."
    )
    claim_text: str | None = None
    semantic_status: SemanticVerificationStatus = "verification_unavailable"
    semantic_explanation: str | None = None
    deterministic_checks: dict[str, Any] = Field(default_factory=dict)


class RAGQueryResponse(BaseModel):
    query_id: uuid.UUID
    conversation_id: uuid.UUID
    workspace_id: uuid.UUID
    question: str
    strategy: str = "vector"
    answer: str
    original_answer: str | None = None
    answer_status: Literal[
        "answered", "partially_supported", "insufficient_evidence", "error"
    ]
    citations: list[RAGCitationRead] = Field(default_factory=list)
    retrieved_sources: list[RetrievedChunkRead] = Field(default_factory=list)
    retrieval_latency_ms: float
    generation_latency_ms: float
    verification_latency_ms: float = 0.0
    embedding_model: str
    embedding_version: str
    reranker_model: str | None = None
    llm_provider: str | None = None
    llm_model: str | None = None
    token_usage: dict[str, Any] = Field(default_factory=dict)
    verification_summary: dict[str, Any] = Field(default_factory=dict)
    trace: RetrievalTraceRead | None = None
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


class ComparativeEvaluationRequest(BaseModel):
    strategies: list[RetrievalStrategy] = Field(
        default_factory=lambda: [
            "keyword",
            "vector",
            "metadata_filtered",
            "hybrid_rrf",
            "hybrid_rerank",
        ]
    )
    top_k_values: list[int] = Field(default_factory=lambda: [1, 3, 5, 10])
    final_top_k: int = Field(default=5, ge=1, le=20)
    keyword_candidates: int = Field(default=20, ge=5, le=100)
    vector_candidates: int = Field(default=20, ge=5, le=100)
    rrf_k: int = Field(default=60, ge=1, le=500)
    rerank_candidates: int = Field(default=15, ge=1, le=50)
    dataset_path: str | None = None


class StrategyBenchmarkMetrics(BaseModel):
    strategy: str
    answerable_questions: int
    unanswerable_questions: int
    recall_at_1: float | None = None
    recall_at_3: float | None = None
    recall_at_5: float | None = None
    recall_at_10: float | None = None
    precision_at_1: float | None = None
    precision_at_3: float | None = None
    precision_at_5: float | None = None
    precision_at_10: float | None = None
    mrr: float | None = None
    ndcg_at_5: float | None = None
    ndcg_at_10: float | None = None
    hit_rate_at_5: float | None = None
    mean_latency_ms: float
    median_latency_ms: float
    p95_latency_ms: float
    mean_rerank_overhead_ms: float = 0.0
    workspace_isolation_pass_rate: float | None = None
    unanswerable_empty_rate: float | None = None
    notes: str | None = None


class ComparativeEvaluationRunRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID | None = None
    suite: str
    dataset_version: str
    config_snapshot: dict[str, Any]
    strategy_summaries: dict[str, StrategyBenchmarkMetrics]
    summary_metrics: dict[str, Any]
    status: str
    created_at: datetime
