import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_workspace_id
from app.core.config import Settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.repositories.rag_repo import RAGQueryRepository
from app.schemas.common import PaginatedResponse
from app.schemas.rag import (
    RAGCitationRead,
    RAGQueryRequest,
    RAGQueryResponse,
    RetrievedChunkRead,
    SemanticSearchRequest,
    SemanticSearchResponse,
)
from app.services.rag.service import RAGService
from app.services.retrieval.service import SemanticRetrievalService

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/search", response_model=SemanticSearchResponse)
def semantic_search(
    payload: SemanticSearchRequest,
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> SemanticSearchResponse:
    service = SemanticRetrievalService(db, settings)
    res = service.search(
        workspace_id=workspace_id,
        query=payload.query,
        top_k=payload.top_k,
        min_similarity=payload.min_similarity,
        document_ids=payload.document_ids,
        doc_type=payload.doc_type,
        doc_identifier=payload.doc_identifier,
        organization=payload.organization,
        vendor_name=payload.vendor_name,
        manufacturer=payload.manufacturer,
    )
    return SemanticSearchResponse(
        workspace_id=workspace_id,
        query=payload.query,
        results=res.results,
        total=len(res.results),
        retrieval_latency_ms=res.retrieval_latency_ms,
        embedding_model=res.embedding_model,
        embedding_version=res.embedding_version,
    )


@router.post("/query", response_model=RAGQueryResponse)
def rag_query(
    payload: RAGQueryRequest,
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RAGQueryResponse:
    service = RAGService(db, settings)
    return service.answer_question(
        workspace_id=workspace_id,
        question=payload.question,
        top_k=payload.top_k,
        min_similarity=payload.min_similarity,
        document_ids=payload.document_ids,
        doc_type=payload.doc_type,
        doc_identifier=payload.doc_identifier,
        organization=payload.organization,
        vendor_name=payload.vendor_name,
        manufacturer=payload.manufacturer,
    )


def _message_to_response(msg, conv_title: str) -> RAGQueryResponse:
    struct = msg.structured_response or {}
    raw_sources = struct.get("retrieved_sources", [])
    retrieved_sources = [RetrievedChunkRead.model_validate(s) for s in raw_sources]
    citations = [
        RAGCitationRead(
            citation_id=c.id,
            chunk_id=c.chunk_id,
            document_id=c.document_id,
            segment_id=c.segment_id,
            start_page=c.start_page,
            end_page=c.end_page,
            supporting_excerpt=c.quote,
            verification_status=c.verification_status,
        )
        for c in (msg.citations or [])
    ]
    return RAGQueryResponse(
        query_id=msg.id,
        conversation_id=msg.conversation_id,
        workspace_id=msg.workspace_id,
        question=conv_title,
        answer=msg.content,
        answer_status=msg.answer_status,
        citations=citations,
        retrieved_sources=retrieved_sources,
        retrieval_latency_ms=msg.retrieval_latency_ms or 0.0,
        generation_latency_ms=msg.generation_latency_ms or 0.0,
        embedding_model=msg.embedding_model or "",
        embedding_version=msg.embedding_version or "",
        llm_provider=msg.llm_provider,
        llm_model=msg.llm_model,
        token_usage=msg.token_usage or {},
        warnings=struct.get("warnings", []),
        limitations=struct.get("limitations", []),
        created_at=msg.created_at,
    )


@router.get("/queries", response_model=PaginatedResponse[RAGQueryResponse])
def list_rag_queries(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
) -> PaginatedResponse[RAGQueryResponse]:
    repo = RAGQueryRepository(db)
    msgs, total = repo.list_queries(workspace_id, limit=limit, offset=offset)
    items = [
        _message_to_response(m, m.conversation.title if m.conversation else "")
        for m in msgs
    ]
    return PaginatedResponse[RAGQueryResponse](
        items=items, total=total, limit=limit, offset=offset
    )


@router.get("/queries/{query_id}", response_model=RAGQueryResponse)
def get_rag_query(
    query_id: uuid.UUID,
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
) -> RAGQueryResponse:
    repo = RAGQueryRepository(db)
    msg = repo.get_query_by_id(workspace_id, query_id)
    if msg is None:
        raise NotFoundError(f"RAG query '{query_id}' not found in workspace.")
    return _message_to_response(msg, msg.conversation.title if msg.conversation else "")
