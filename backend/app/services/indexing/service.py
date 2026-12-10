import hashlib
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, literal_column
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models.document import Document, DocumentMetadata, DocumentPage, DocumentSegment
from app.models.rag import DocumentChunk
from app.repositories.document_repo import DocumentRepository
from app.repositories.rag_repo import ChunkRepository
from app.services.chunking.service import DocumentChunkingService
from app.services.embeddings.base import EmbeddingProvider
from app.services.embeddings.factory import get_embedding_provider

logger = get_logger(__name__)


@dataclass
class IndexingOutcome:
    document_id: uuid.UUID
    indexing_status: str
    chunk_count: int
    skipped_unchanged: bool
    embedding_model: str
    embedding_version: str
    chunking_version: str
    chunking_ms: float = 0.0
    embedding_ms: float = 0.0


def compute_document_index_digest(
    *,
    pages: list[DocumentPage],
    segments: list[DocumentSegment],
    metadata_records: list[DocumentMetadata],
    chunking_version: str,
    embedding_model: str,
    embedding_version: str,
) -> str:
    """Deterministic digest of extracted content + chunk/embedding configuration."""
    h = hashlib.sha256()
    h.update(f"{chunking_version}|{embedding_model}|{embedding_version}\n".encode())
    for p in sorted(pages, key=lambda x: x.page_number):
        h.update(f"P{p.page_number}:{p.extracted_text}\n".encode())
    for s in sorted(segments, key=lambda x: x.segment_index):
        h.update(f"S{s.segment_index}:{s.start_page}-{s.end_page}:{s.doc_type}\n".encode())
    for m in sorted(metadata_records, key=lambda x: str(x.segment_id)):
        h.update(
            f"M{m.segment_id}:{m.title}|{m.doc_identifier}|{m.organization}|{m.vendor_name}|"
            f"{m.manufacturer}|{m.effective_date}|{m.expiration_date}\n".encode()
        )
    return h.hexdigest()


class IndexingService:
    """Chunks processed documents, generates local embeddings, and persists chunks atomically."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        *,
        embedding_provider: EmbeddingProvider | None = None,
        chunker: DocumentChunkingService | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.doc_repo = DocumentRepository(db)
        self.chunk_repo = ChunkRepository(db)
        self.embedding_provider = embedding_provider or get_embedding_provider(settings)
        self.chunker = chunker or DocumentChunkingService(settings)

    def index_document(
        self,
        workspace_id: uuid.UUID,
        document_id: uuid.UUID,
        *,
        force: bool = False,
    ) -> IndexingOutcome:
        doc: Document | None = self.doc_repo.get_by_id(workspace_id, document_id)
        if doc is None:
            raise NotFoundError(f"Document '{document_id}' not found in workspace.")

        if doc.status not in ("PROCESSED", "NEEDS_REVIEW"):
            raise ValidationError(
                f"Document '{document_id}' must finish Phase 1 processing before indexing "
                f"(current status={doc.status})."
            )

        pages, _ = self.doc_repo.list_pages(workspace_id, document_id, limit=5000, offset=0)
        segments = self.doc_repo.list_segments(workspace_id, document_id)
        metadata_records = self.doc_repo.list_metadata(workspace_id, document_id)

        if not pages or not segments:
            raise ValidationError(
                f"Document '{document_id}' has no extracted pages or segments to index."
            )

        source_digest = compute_document_index_digest(
            pages=pages,
            segments=segments,
            metadata_records=metadata_records,
            chunking_version=self.settings.CHUNKING_VERSION,
            embedding_model=self.embedding_provider.model_name,
            embedding_version=self.embedding_provider.model_version,
        )

        existing_count = self.chunk_repo.count_for_document(workspace_id, document_id)
        if (
            not force
            and doc.indexing_status == "INDEXED"
            and doc.indexed_content_hash == source_digest
            and existing_count > 0
        ):
            logger.info(
                "Skipping unchanged document re-indexing",
                extra={
                    "extra_fields": {
                        "document_id": str(document_id),
                        "chunk_count": existing_count,
                    }
                },
            )
            return IndexingOutcome(
                document_id=document_id,
                indexing_status="INDEXED",
                chunk_count=existing_count,
                skipped_unchanged=True,
                embedding_model=self.embedding_provider.model_name,
                embedding_version=self.embedding_provider.model_version,
                chunking_version=self.settings.CHUNKING_VERSION,
            )

        prev_status = doc.indexing_status
        doc.indexing_status = "INDEXING"
        doc.indexing_error = None
        self.db.commit()

        try:
            t0 = time.perf_counter()
            candidates = self.chunker.chunk_document(
                workspace_id=workspace_id,
                document_id=document_id,
                document_filename=doc.original_filename,
                pages=pages,
                segments=segments,
                metadata_records=metadata_records,
            )
            chunking_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            if not candidates:
                raise ValidationError(
                    f"Document '{document_id}' yielded zero non-empty text chunks."
                )

            # Generate all embeddings BEFORE mutating existing valid chunks in PostgreSQL.
            embed_res = self.embedding_provider.embed_documents([c.chunk_text for c in candidates])

            bind = self.db.get_bind()
            is_postgres = bind is not None and bind.dialect.name == "postgresql"

            db_chunks: list[DocumentChunk] = []
            for cand, vec in zip(candidates, embed_res.vectors, strict=True):
                snap = cand.metadata_snapshot or {}
                id_rev_text = " ".join(
                    str(snap.get(k) or "") for k in ("doc_identifier", "revision_number")
                ).strip()
                meta_text = " ".join(
                    str(snap.get(k) or "")
                    for k in ("title", "organization", "vendor_name", "manufacturer")
                ).strip()
                if is_postgres:
                    tsv_expr = (
                        func.setweight(func.to_tsvector("simple", id_rev_text), literal_column("'A'"))
                        .op("||")(func.setweight(func.to_tsvector("english", meta_text), literal_column("'B'")))
                        .op("||")(func.setweight(func.to_tsvector("english", cand.chunk_text), literal_column("'C'")))
                        .op("||")(func.setweight(func.to_tsvector("simple", cand.chunk_text), literal_column("'D'")))
                    )
                else:
                    tsv_expr = f"{id_rev_text} {meta_text} {cand.chunk_text}".strip()

                db_chunks.append(
                    DocumentChunk(
                        id=cand.chunk_id,
                        workspace_id=workspace_id,
                        document_id=document_id,
                        segment_id=cand.segment_id,
                        chunk_index=cand.chunk_index,
                        start_page=cand.start_page,
                        end_page=cand.end_page,
                        page_numbers=cand.page_numbers,
                        doc_type=cand.doc_type,
                        chunk_text=cand.chunk_text,
                        token_count=cand.token_count,
                        content_hash=cand.content_hash,
                        chunking_version=cand.chunking_version,
                        embedding_model=embed_res.model_name,
                        embedding_version=embed_res.model_version,
                        metadata_snapshot=cand.metadata_snapshot,
                        embedding=vec,
                        search_tsv=tsv_expr,
                    )
                )

            self.chunk_repo.replace_document_chunks(workspace_id, document_id, db_chunks)
            doc.indexing_status = "INDEXED"
            doc.indexing_error = None
            doc.indexed_at = datetime.now(UTC)
            doc.indexed_content_hash = source_digest
            self.db.commit()

            logger.info(
                "Document indexed into vector storage",
                extra={
                    "extra_fields": {
                        "document_id": str(document_id),
                        "chunks": len(db_chunks),
                        "chunking_ms": chunking_ms,
                        "embedding_ms": embed_res.latency_ms,
                    }
                },
            )
            return IndexingOutcome(
                document_id=document_id,
                indexing_status="INDEXED",
                chunk_count=len(db_chunks),
                skipped_unchanged=False,
                embedding_model=embed_res.model_name,
                embedding_version=embed_res.model_version,
                chunking_version=self.settings.CHUNKING_VERSION,
                chunking_ms=chunking_ms,
                embedding_ms=embed_res.latency_ms,
            )
        except Exception as exc:
            self.db.rollback()
            refreshed = self.doc_repo.get_by_id(workspace_id, document_id)
            if refreshed is not None:
                # Preserve INDEXED status if prior valid chunks still exist; otherwise mark FAILED
                still_has_chunks = self.chunk_repo.count_for_document(workspace_id, document_id) > 0
                refreshed.indexing_status = (
                    "INDEXED" if (prev_status == "INDEXED" and still_has_chunks) else "FAILED"
                )
                refreshed.indexing_error = str(exc)[:1000]
                self.db.commit()
            raise
