import uuid

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentMetadata, DocumentPage, DocumentSegment


class DocumentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, workspace_id: uuid.UUID, document_id: uuid.UUID) -> Document | None:
        stmt = select(Document).where(
            Document.id == document_id,
            Document.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def get_by_sha256(self, workspace_id: uuid.UUID, sha256_hash: str) -> Document | None:
        stmt = select(Document).where(
            Document.workspace_id == workspace_id,
            Document.sha256_hash == sha256_hash,
        )
        return self.db.scalar(stmt)

    def list_documents(
        self,
        workspace_id: uuid.UUID,
        *,
        status: str | None = None,
        doc_type: str | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Document], int]:
        base = select(Document).where(Document.workspace_id == workspace_id)
        if status:
            base = base.where(Document.status == status)
        if search:
            pattern = f"%{search}%"
            base = base.where(
                or_(
                    Document.original_filename.ilike(pattern),
                    Document.filename.ilike(pattern),
                )
            )
        if doc_type:
            subq = select(DocumentSegment.document_id).where(
                DocumentSegment.workspace_id == workspace_id,
                DocumentSegment.doc_type == doc_type,
            )
            base = base.where(Document.id.in_(subq))

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items_stmt = base.order_by(Document.created_at.desc()).limit(limit).offset(offset)
        items = list(self.db.scalars(items_stmt).all())
        return items, int(total)

    def create(
        self,
        *,
        document_id: uuid.UUID,
        workspace_id: uuid.UUID,
        filename: str,
        original_filename: str,
        content_type: str,
        file_size_bytes: int,
        sha256_hash: str,
        storage_uri: str,
        page_count: int,
        status: str = "QUEUED",
    ) -> Document:
        doc = Document(
            id=document_id,
            workspace_id=workspace_id,
            filename=filename,
            original_filename=original_filename,
            content_type=content_type,
            file_size_bytes=file_size_bytes,
            sha256_hash=sha256_hash,
            storage_uri=storage_uri,
            page_count=page_count,
            status=status,
        )
        self.db.add(doc)
        self.db.flush()
        return doc

    def update_status(
        self,
        document: Document,
        status: str,
        error_message: str | None = None,
    ) -> Document:
        document.status = status
        document.error_message = error_message
        self.db.add(document)
        self.db.flush()
        return document

    def clear_derived_artifacts(self, workspace_id: uuid.UUID, document_id: uuid.UUID) -> None:
        """Delete previous derived pages, segments, metadata before idempotent reprocessing."""
        self.db.execute(
            delete(DocumentMetadata).where(
                DocumentMetadata.document_id == document_id,
                DocumentMetadata.workspace_id == workspace_id,
            )
        )
        self.db.execute(
            delete(DocumentSegment).where(
                DocumentSegment.document_id == document_id,
                DocumentSegment.workspace_id == workspace_id,
            )
        )
        self.db.execute(
            delete(DocumentPage).where(
                DocumentPage.document_id == document_id,
                DocumentPage.workspace_id == workspace_id,
            )
        )
        self.db.flush()

    def list_pages(
        self,
        workspace_id: uuid.UUID,
        document_id: uuid.UUID,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[DocumentPage], int]:
        base = select(DocumentPage).where(
            DocumentPage.workspace_id == workspace_id,
            DocumentPage.document_id == document_id,
        )
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        stmt = base.order_by(DocumentPage.page_number.asc()).limit(limit).offset(offset)
        return list(self.db.scalars(stmt).all()), int(total)

    def list_segments(self, workspace_id: uuid.UUID, document_id: uuid.UUID) -> list[DocumentSegment]:
        stmt = (
            select(DocumentSegment)
            .where(
                DocumentSegment.workspace_id == workspace_id,
                DocumentSegment.document_id == document_id,
            )
            .order_by(DocumentSegment.segment_index.asc())
        )
        return list(self.db.scalars(stmt).all())

    def list_metadata(self, workspace_id: uuid.UUID, document_id: uuid.UUID) -> list[DocumentMetadata]:
        stmt = (
            select(DocumentMetadata)
            .where(
                DocumentMetadata.workspace_id == workspace_id,
                DocumentMetadata.document_id == document_id,
            )
            .order_by(DocumentMetadata.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def count_segments(self, workspace_id: uuid.UUID, document_id: uuid.UUID) -> int:
        stmt = select(func.count()).where(
            DocumentSegment.workspace_id == workspace_id,
            DocumentSegment.document_id == document_id,
        )
        return int(self.db.scalar(stmt) or 0)
