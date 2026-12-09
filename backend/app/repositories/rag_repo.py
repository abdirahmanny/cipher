import uuid
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.rag import Citation, Conversation, DocumentChunk, Message


class ChunkRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_by_document(
        self,
        workspace_id: uuid.UUID,
        document_id: uuid.UUID,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[DocumentChunk], int]:
        base = select(DocumentChunk).where(
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.document_id == document_id,
        )
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        stmt = (
            base.order_by(DocumentChunk.start_page.asc(), DocumentChunk.chunk_index.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all()), int(total)

    def count_for_document(self, workspace_id: uuid.UUID, document_id: uuid.UUID) -> int:
        stmt = select(func.count()).where(
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.document_id == document_id,
        )
        return int(self.db.scalar(stmt) or 0)

    def get_latest_chunk_meta(
        self, workspace_id: uuid.UUID, document_id: uuid.UUID
    ) -> DocumentChunk | None:
        stmt = (
            select(DocumentChunk)
            .where(
                DocumentChunk.workspace_id == workspace_id,
                DocumentChunk.document_id == document_id,
            )
            .order_by(DocumentChunk.created_at.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def replace_document_chunks(
        self,
        workspace_id: uuid.UUID,
        document_id: uuid.UUID,
        chunks: list[DocumentChunk],
    ) -> None:
        """Atomically replace all chunks for a document inside the caller's transaction."""
        self.db.execute(
            delete(DocumentChunk).where(
                DocumentChunk.workspace_id == workspace_id,
                DocumentChunk.document_id == document_id,
            )
        )
        for chunk in chunks:
            self.db.add(chunk)
        self.db.flush()

    def search_vector(
        self,
        workspace_id: uuid.UUID,
        query_embedding: list[float],
        *,
        top_k: int = 5,
        document_ids: list[uuid.UUID] | None = None,
        doc_type: str | None = None,
        doc_identifier: str | None = None,
        organization: str | None = None,
        vendor_name: str | None = None,
        manufacturer: str | None = None,
    ) -> list[tuple[DocumentChunk, float]]:
        """Execute workspace-scoped exact cosine similarity search via pgvector (or SQLite fallback)."""
        bind = self.db.get_bind()
        is_postgres = bind is not None and bind.dialect.name == "postgresql"

        stmt = (
            select(DocumentChunk)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.workspace_id == workspace_id,
                Document.workspace_id == workspace_id,
                Document.indexing_status == "INDEXED",
            )
        )

        if document_ids:
            stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))
        if doc_type:
            stmt = stmt.where(DocumentChunk.doc_type == doc_type)

        if is_postgres:
            if doc_identifier:
                stmt = stmt.where(
                    DocumentChunk.metadata_snapshot["doc_identifier"].astext.ilike(
                        f"%{doc_identifier}%"
                    )
                )
            if organization:
                stmt = stmt.where(
                    DocumentChunk.metadata_snapshot["organization"].astext.ilike(
                        f"%{organization}%"
                    )
                )
            if vendor_name:
                stmt = stmt.where(
                    DocumentChunk.metadata_snapshot["vendor_name"].astext.ilike(f"%{vendor_name}%")
                )
            if manufacturer:
                stmt = stmt.where(
                    DocumentChunk.metadata_snapshot["manufacturer"].astext.ilike(
                        f"%{manufacturer}%"
                    )
                )

            distance_col = DocumentChunk.embedding.cosine_distance(query_embedding).label(
                "cosine_distance"
            )
            pg_stmt = stmt.add_columns(distance_col).order_by(distance_col.asc()).limit(top_k)
            rows = self.db.execute(pg_stmt).all()
            return [(row[0], float(row[1])) for row in rows]

        # SQLite unit-test fallback: filter JSON metadata & rank exact cosine distance in Python
        candidates = list(self.db.scalars(stmt).all())
        filtered: list[DocumentChunk] = []
        for ch in candidates:
            snap = ch.metadata_snapshot or {}
            if doc_identifier and doc_identifier.lower() not in str(snap.get("doc_identifier") or "").lower():
                continue
            if organization and organization.lower() not in str(snap.get("organization") or "").lower():
                continue
            if vendor_name and vendor_name.lower() not in str(snap.get("vendor_name") or "").lower():
                continue
            if manufacturer and manufacturer.lower() not in str(snap.get("manufacturer") or "").lower():
                continue
            filtered.append(ch)

        import numpy as np

        q = np.asarray(query_embedding, dtype=np.float32)
        q_norm = float(np.linalg.norm(q)) or 1.0
        scored: list[tuple[DocumentChunk, float]] = []
        for ch in filtered:
            v = np.asarray(ch.embedding, dtype=np.float32)
            v_norm = float(np.linalg.norm(v)) or 1.0
            cos_sim = float(np.dot(q, v) / (q_norm * v_norm))
            scored.append((ch, max(0.0, 1.0 - cos_sim)))
        scored.sort(key=lambda pair: pair[1])
        return scored[:top_k]


class RAGQueryRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_single_turn_interaction(
        self,
        *,
        workspace_id: uuid.UUID,
        question: str,
        metadata_filters: dict[str, Any],
        answer: str,
        answer_status: str,
        structured_response: dict[str, Any],
        retrieved_chunk_ids: list[str],
        retrieval_config: dict[str, Any],
        embedding_model: str,
        embedding_version: str,
        llm_provider: str | None,
        llm_model: str | None,
        retrieval_latency_ms: float,
        generation_latency_ms: float,
        token_usage: dict[str, Any],
        error_message: str | None,
        citations_data: list[dict[str, Any]],
    ) -> tuple[Conversation, Message, list[Citation]]:
        conv = Conversation(
            workspace_id=workspace_id,
            title=question[:200],
            metadata_filters=metadata_filters,
        )
        self.db.add(conv)
        self.db.flush()

        user_msg = Message(
            conversation_id=conv.id,
            workspace_id=workspace_id,
            role="user",
            content=question,
            answer_status="submitted",
            retrieval_config=retrieval_config,
        )
        self.db.add(user_msg)

        assistant_msg = Message(
            conversation_id=conv.id,
            workspace_id=workspace_id,
            role="assistant",
            content=answer,
            answer_status=answer_status,
            structured_response=structured_response,
            retrieved_chunk_ids=retrieved_chunk_ids,
            retrieval_config=retrieval_config,
            embedding_model=embedding_model,
            embedding_version=embedding_version,
            llm_provider=llm_provider,
            llm_model=llm_model,
            retrieval_latency_ms=retrieval_latency_ms,
            generation_latency_ms=generation_latency_ms,
            token_usage=token_usage,
            error_message=error_message,
        )
        self.db.add(assistant_msg)
        self.db.flush()

        created_citations: list[Citation] = []
        for c in citations_data:
            is_valid = c.get("verification_status", "valid_reference") == "valid_reference"
            cit = Citation(
                message_id=assistant_msg.id,
                workspace_id=workspace_id,
                document_id=c.get("document_id") if is_valid else None,
                segment_id=c.get("segment_id") if is_valid else None,
                chunk_id=c.get("chunk_id") if is_valid else None,
                start_page=c.get("start_page") if is_valid else None,
                end_page=c.get("end_page") if is_valid else None,
                quote=str(c.get("supporting_excerpt") or "")[:1000],
                verification_status=c.get("verification_status", "valid_reference"),
            )
            self.db.add(cit)
            created_citations.append(cit)
        self.db.flush()
        return conv, assistant_msg, created_citations

    def list_queries(
        self,
        workspace_id: uuid.UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Message], int]:
        base = select(Message).where(
            Message.workspace_id == workspace_id,
            Message.role == "assistant",
        )
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        stmt = base.order_by(Message.created_at.desc()).limit(limit).offset(offset)
        return list(self.db.scalars(stmt).all()), int(total)

    def get_query_by_id(self, workspace_id: uuid.UUID, query_id: uuid.UUID) -> Message | None:
        stmt = select(Message).where(
            Message.id == query_id,
            Message.workspace_id == workspace_id,
            Message.role == "assistant",
        )
        return self.db.scalar(stmt)
