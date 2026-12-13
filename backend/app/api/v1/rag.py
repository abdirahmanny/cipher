import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import (
    REQUIRES_RAG_QUERY,
    REQUIRES_TRACE_READ,
    WorkspaceContext,
    get_app_settings,
)
from app.core.cache import get_cache_registry
from app.core.config import Settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.permissions import Permission
from app.models.rag import RetrievalTrace
from app.repositories.rag_repo import RAGQueryRepository
from app.schemas.common import PaginatedResponse
from app.schemas.rag import (
    MetadataFiltersInput,
    RAGCitationRead,
    RAGQueryRequest,
    RAGQueryResponse,
    RetrievalTraceRead,
    RetrievedChunkRead,
    SemanticSearchRequest,
    SemanticSearchResponse,
)
from app.services.rag.service import RAGService
from app.services.retrieval.service import SemanticRetrievalService

router = APIRouter(prefix="/rag", tags=["rag"])


def _trace_model_to_read(tr: RetrievalTrace) -> RetrievalTraceRead:
    return RetrievalTraceRead(
        trace_id=tr.id,
        message_id=tr.message_id,
        workspace_id=tr.workspace_id,
        strategy=tr.strategy,
        applied_filters=tr.applied_filters or {},
        inferred_filters=tr.inferred_filters or {},
        stage_latencies=tr.stage_latencies or {},
        candidate_counts=tr.candidate_counts or {},
        model_versions=tr.model_versions or {},
        ranking_comparison=tr.ranking_comparison or [],
        excluded_candidates=tr.excluded_candidates or [],
        fallback_used=bool(tr.fallback_used),
        warnings=tr.warnings or [],
        errors=tr.errors or [],
        created_at=tr.created_at,
    )


def _extract_filters(payload: MetadataFiltersInput) -> MetadataFiltersInput:
    return MetadataFiltersInput(
        document_ids=payload.document_ids,
        doc_type=payload.doc_type,
        doc_identifier=payload.doc_identifier,
        organization=payload.organization,
        vendor_name=payload.vendor_name,
        manufacturer=payload.manufacturer,
        revision_number=payload.revision_number,
        effective_date_from=payload.effective_date_from,
        effective_date_to=payload.effective_date_to,
        expiration_date_from=payload.expiration_date_from,
        expiration_date_to=payload.expiration_date_to,
        compliance_status=payload.compliance_status,
    )


@router.post("/search", response_model=SemanticSearchResponse)
def semantic_search(
    payload: SemanticSearchRequest,
    ctx: WorkspaceContext = Depends(REQUIRES_RAG_QUERY),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> SemanticSearchResponse:
    workspace_id = ctx.workspace_id
    can_view_trace = Permission.TRACE_READ.value in ctx.permissions
    service = SemanticRetrievalService(db, settings)
    res = service.search(
        workspace_id=workspace_id,
        query=payload.query,
        strategy=payload.strategy,
        top_k=payload.top_k,
        min_similarity=payload.min_similarity,
        keyword_candidates=payload.keyword_candidates,
        vector_candidates=payload.vector_candidates,
        rrf_k=payload.rrf_k,
        rerank_candidates=payload.rerank_candidates,
        apply_inferred_filters=payload.apply_inferred_filters,
        filters=_extract_filters(payload),
    )
    if res.trace is not None:
        repo = RAGQueryRepository(db)
        tr_obj = repo.create_trace(
            workspace_id=workspace_id,
            message_id=None,
            strategy=res.trace.strategy,
            applied_filters=res.trace.applied_filters,
            inferred_filters=res.trace.inferred_filters,
            stage_latencies=res.trace.stage_latencies,
            candidate_counts=res.trace.candidate_counts,
            model_versions=res.trace.model_versions,
            ranking_comparison=res.trace.ranking_comparison,
            excluded_candidates=res.trace.excluded_candidates,
            fallback_used=res.trace.fallback_used,
            warnings=res.trace.warnings,
            errors=res.trace.errors,
        )
        db.commit()
        res.trace.trace_id = tr_obj.id
        res.trace.created_at = tr_obj.created_at

    return SemanticSearchResponse(
        workspace_id=workspace_id,
        query=payload.query,
        strategy=res.strategy,
        results=res.results,
        total=len(res.results),
        retrieval_latency_ms=res.retrieval_latency_ms,
        embedding_model=res.embedding_model,
        embedding_version=res.embedding_version,
        reranker_model=res.reranker_model,
        rerank_fallback_used=res.rerank_fallback_used,
        trace=res.trace if can_view_trace else None,
    )


@router.post("/query", response_model=RAGQueryResponse)
def rag_query(
    payload: RAGQueryRequest,
    ctx: WorkspaceContext = Depends(REQUIRES_RAG_QUERY),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RAGQueryResponse:
    can_view_trace = Permission.TRACE_READ.value in ctx.permissions
    service = RAGService(db, settings)
    resp = service.answer_question(
        workspace_id=ctx.workspace_id,
        question=payload.question,
        strategy=payload.strategy,
        top_k=payload.top_k,
        min_similarity=payload.min_similarity,
        keyword_candidates=payload.keyword_candidates,
        vector_candidates=payload.vector_candidates,
        rrf_k=payload.rrf_k,
        rerank_candidates=payload.rerank_candidates,
        apply_inferred_filters=payload.apply_inferred_filters,
        semantic_verification_mode=payload.semantic_verification_mode,
        filters=_extract_filters(payload),
    )
    if not can_view_trace:
        resp.trace = None
        resp.original_answer = None
    get_cache_registry().dashboard_summaries.invalidate_prefix(f"ws:{ctx.workspace_id}:")
    return resp


def _message_to_response(
    msg, conv_title: str, *, include_trace: bool = True
) -> RAGQueryResponse:
    struct = msg.structured_response or {}
    raw_sources = struct.get("retrieved_sources", [])
    retrieved_sources = [RetrievedChunkRead.model_validate(s) for s in raw_sources]
    src_by_chunk = {str(s.chunk_id): s for s in retrieved_sources}
    citations = []
    for c in msg.citations or []:
        matched_src = src_by_chunk.get(str(c.chunk_id)) if c.chunk_id else None
        citations.append(
            RAGCitationRead(
                citation_id=c.id,
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                segment_id=c.segment_id,
                document_title=matched_src.document_title if matched_src else None,
                doc_identifier=matched_src.doc_identifier if matched_src else None,
                start_page=c.start_page,
                end_page=c.end_page,
                page_numbers=matched_src.page_numbers if matched_src else [],
                supporting_excerpt=c.quote,
                verification_status=c.verification_status,
                claim_text=c.claim_text,
                semantic_status=c.semantic_status or "verification_unavailable",
                semantic_explanation=c.semantic_explanation,
                deterministic_checks=c.deterministic_checks or {},
            )
        )
    trace_read = (
        _trace_model_to_read(msg.retrieval_trace)
        if (include_trace and msg.retrieval_trace)
        else None
    )
    return RAGQueryResponse(
        query_id=msg.id,
        conversation_id=msg.conversation_id,
        workspace_id=msg.workspace_id,
        question=conv_title,
        strategy=struct.get("strategy", (msg.retrieval_config or {}).get("strategy", "vector")),
        answer=msg.content,
        original_answer=msg.original_answer if include_trace else None,
        answer_status=msg.answer_status,
        citations=citations,
        retrieved_sources=retrieved_sources,
        retrieval_latency_ms=msg.retrieval_latency_ms or 0.0,
        generation_latency_ms=msg.generation_latency_ms or 0.0,
        verification_latency_ms=float(struct.get("verification_latency_ms") or 0.0),
        embedding_model=msg.embedding_model or "",
        embedding_version=msg.embedding_version or "",
        reranker_model=struct.get("reranker_model"),
        llm_provider=msg.llm_provider,
        llm_model=msg.llm_model,
        token_usage=msg.token_usage or {},
        verification_summary=msg.verification_summary or {},
        trace=trace_read,
        warnings=struct.get("warnings", []),
        limitations=struct.get("limitations", []),
        created_at=msg.created_at,
    )


@router.get("/queries", response_model=PaginatedResponse[RAGQueryResponse])
def list_rag_queries(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(REQUIRES_RAG_QUERY),
    db: Session = Depends(get_db),
) -> PaginatedResponse[RAGQueryResponse]:
    include_trace = Permission.TRACE_READ.value in ctx.permissions
    repo = RAGQueryRepository(db)
    msgs, total = repo.list_queries(ctx.workspace_id, limit=limit, offset=offset)
    items = [
        _message_to_response(
            m,
            m.conversation.title if m.conversation else "",
            include_trace=include_trace,
        )
        for m in msgs
    ]
    return PaginatedResponse[RAGQueryResponse](
        items=items, total=total, limit=limit, offset=offset
    )


@router.get("/queries/{query_id}", response_model=RAGQueryResponse)
def get_rag_query(
    query_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(REQUIRES_RAG_QUERY),
    db: Session = Depends(get_db),
) -> RAGQueryResponse:
    include_trace = Permission.TRACE_READ.value in ctx.permissions
    repo = RAGQueryRepository(db)
    msg = repo.get_query_by_id(ctx.workspace_id, query_id)
    if msg is None:
        raise NotFoundError(f"RAG query '{query_id}' not found in workspace.")
    return _message_to_response(
        msg,
        msg.conversation.title if msg.conversation else "",
        include_trace=include_trace,
    )


@router.get("/traces", response_model=PaginatedResponse[RetrievalTraceRead])
def list_retrieval_traces(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(REQUIRES_TRACE_READ),
    db: Session = Depends(get_db),
) -> PaginatedResponse[RetrievalTraceRead]:
    repo = RAGQueryRepository(db)
    rows, total = repo.list_traces(ctx.workspace_id, limit=limit, offset=offset)
    return PaginatedResponse[RetrievalTraceRead](
        items=[_trace_model_to_read(tr) for tr in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/traces/{trace_or_query_id}", response_model=RetrievalTraceRead)
def get_retrieval_trace(
    trace_or_query_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(REQUIRES_TRACE_READ),
    db: Session = Depends(get_db),
) -> RetrievalTraceRead:
    repo = RAGQueryRepository(db)
    tr = repo.get_trace(ctx.workspace_id, trace_or_query_id)
    if tr is None:
        raise NotFoundError(f"Retrieval trace '{trace_or_query_id}' not found in workspace.")
    return _trace_model_to_read(tr)
