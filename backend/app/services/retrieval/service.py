import time
import uuid
from dataclasses import dataclass

from llama_index.core.retrievers import BaseRetriever
from llama_index.core.schema import NodeWithScore, QueryBundle, TextNode
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ValidationError
from app.repositories.rag_repo import ChunkRepository
from app.schemas.rag import RetrievedChunkRead
from app.services.embeddings.base import EmbeddingProvider
from app.services.embeddings.factory import get_embedding_provider


@dataclass
class SemanticSearchResult:
    results: list[RetrievedChunkRead]
    retrieval_latency_ms: float
    embedding_model: str
    embedding_version: str


class SemanticRetrievalService:
    """Workspace-scoped exact cosine similarity retrieval over PostgreSQL + pgvector."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        *,
        embedding_provider: EmbeddingProvider | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.chunk_repo = ChunkRepository(db)
        self.embedding_provider = embedding_provider or get_embedding_provider(settings)

    def search(
        self,
        *,
        workspace_id: uuid.UUID,
        query: str,
        top_k: int | None = None,
        min_similarity: float | None = None,
        document_ids: list[uuid.UUID] | None = None,
        doc_type: str | None = None,
        doc_identifier: str | None = None,
        organization: str | None = None,
        vendor_name: str | None = None,
        manufacturer: str | None = None,
    ) -> SemanticSearchResult:
        cleaned_query = query.strip()
        if not cleaned_query:
            raise ValidationError("Search query cannot be empty.")
        if len(cleaned_query) > self.settings.RAG_MAX_QUERY_CHARS:
            raise ValidationError(
                f"Query length ({len(cleaned_query)}) exceeds maximum allowed "
                f"({self.settings.RAG_MAX_QUERY_CHARS} characters)."
            )

        effective_top_k = top_k or self.settings.RAG_TOP_K_DEFAULT
        effective_min_sim = (
            self.settings.RAG_MIN_SIMILARITY_DEFAULT
            if min_similarity is None
            else min_similarity
        )

        t0 = time.perf_counter()
        query_emb = self.embedding_provider.embed_query(cleaned_query)

        rows = self.chunk_repo.search_vector(
            workspace_id,
            query_emb.vector,
            top_k=effective_top_k,
            document_ids=document_ids,
            doc_type=doc_type,
            doc_identifier=doc_identifier,
            organization=organization,
            vendor_name=vendor_name,
            manufacturer=manufacturer,
        )

        results: list[RetrievedChunkRead] = []
        for chunk, cosine_distance in rows:
            similarity = max(-1.0, min(1.0, 1.0 - float(cosine_distance)))
            if similarity < effective_min_sim:
                continue
            snap = chunk.metadata_snapshot or {}
            title = snap.get("title") or snap.get("filename")
            results.append(
                RetrievedChunkRead(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    segment_id=chunk.segment_id,
                    document_title=title,
                    doc_identifier=snap.get("doc_identifier"),
                    doc_type=chunk.doc_type,
                    start_page=chunk.start_page,
                    end_page=chunk.end_page,
                    page_numbers=chunk.page_numbers or list(range(chunk.start_page, chunk.end_page + 1)),
                    text=chunk.chunk_text,
                    similarity_score=round(similarity, 4),
                    cosine_distance=round(float(cosine_distance), 4),
                    metadata=snap,
                    embedding_model=chunk.embedding_model,
                    embedding_version=chunk.embedding_version,
                )
            )

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return SemanticSearchResult(
            results=results,
            retrieval_latency_ms=latency_ms,
            embedding_model=query_emb.model_name,
            embedding_version=query_emb.model_version,
        )


class CipherLlamaIndexRetriever(BaseRetriever):
    """LlamaIndex BaseRetriever adapter backed by canonical PostgreSQL document_chunks."""

    def __init__(
        self,
        retrieval_service: SemanticRetrievalService,
        *,
        workspace_id: uuid.UUID,
        top_k: int = 5,
        min_similarity: float | None = None,
        document_ids: list[uuid.UUID] | None = None,
        doc_type: str | None = None,
        doc_identifier: str | None = None,
        organization: str | None = None,
        vendor_name: str | None = None,
        manufacturer: str | None = None,
    ) -> None:
        super().__init__()
        self._service = retrieval_service
        self._workspace_id = workspace_id
        self._top_k = top_k
        self._min_similarity = min_similarity
        self._document_ids = document_ids
        self._doc_type = doc_type
        self._doc_identifier = doc_identifier
        self._organization = organization
        self._vendor_name = vendor_name
        self._manufacturer = manufacturer
        self.last_search_result: SemanticSearchResult | None = None

    def _retrieve(self, query_bundle: QueryBundle) -> list[NodeWithScore]:
        search_res = self._service.search(
            workspace_id=self._workspace_id,
            query=query_bundle.query_str,
            top_k=self._top_k,
            min_similarity=self._min_similarity,
            document_ids=self._document_ids,
            doc_type=self._doc_type,
            doc_identifier=self._doc_identifier,
            organization=self._organization,
            vendor_name=self._vendor_name,
            manufacturer=self._manufacturer,
        )
        self.last_search_result = search_res

        nodes: list[NodeWithScore] = []
        for item in search_res.results:
            node = TextNode(
                id_=str(item.chunk_id),
                text=item.text,
                metadata={
                    "chunk_id": str(item.chunk_id),
                    "document_id": str(item.document_id),
                    "segment_id": str(item.segment_id),
                    "document_title": item.document_title,
                    "doc_identifier": item.doc_identifier,
                    "doc_type": item.doc_type,
                    "start_page": item.start_page,
                    "end_page": item.end_page,
                    "page_numbers": item.page_numbers,
                    "cosine_distance": item.cosine_distance,
                },
            )
            nodes.append(NodeWithScore(node=node, score=item.similarity_score))
        return nodes
