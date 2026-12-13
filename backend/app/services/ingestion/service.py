import uuid

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import get_logger
from app.repositories.document_repo import DocumentRepository
from app.repositories.job_repo import JobRepository
from app.schemas.document import DocumentUploadItemResult
from app.services.ingestion.storage import LocalStorageBackend, sanitize_filename
from app.services.ingestion.validator import validate_pdf_bytes

logger = get_logger(__name__)


class IngestionService:
    """Validates, deduplicates, stores PDFs, and creates persistent processing jobs."""

    def __init__(self, db: Session, settings: Settings, storage: LocalStorageBackend) -> None:
        self.db = db
        self.settings = settings
        self.storage = storage
        self.doc_repo = DocumentRepository(db)
        self.job_repo = JobRepository(db)

    def ingest_pdf(
        self,
        *,
        workspace_id: uuid.UUID,
        original_filename: str,
        content_type: str | None,
        content: bytes,
    ) -> DocumentUploadItemResult:
        validation = validate_pdf_bytes(
            content,
            filename=original_filename,
            content_type=content_type,
            max_size_bytes=self.settings.max_upload_size_bytes,
            max_pages=self.settings.MAX_PDF_PAGES,
        )
        if not validation.valid or not validation.sha256_hash:
            logger.warning(
                "PDF validation failed",
                extra={"extra_fields": {"filename": original_filename, "error": validation.error}},
            )
            return DocumentUploadItemResult(
                filename=original_filename,
                status="rejected",
                sha256_hash=validation.sha256_hash,
                error=validation.error,
            )

        existing = self.doc_repo.get_by_sha256(workspace_id, validation.sha256_hash)
        if existing is not None:
            logger.info(
                "Duplicate PDF detected in workspace",
                extra={
                    "extra_fields": {
                        "workspace_id": str(workspace_id),
                        "duplicate_of": str(existing.id),
                        "sha256": validation.sha256_hash,
                    }
                },
            )
            return DocumentUploadItemResult(
                filename=original_filename,
                status="duplicate",
                duplicate_of_document_id=existing.id,
                sha256_hash=validation.sha256_hash,
                page_count=existing.page_count,
                error=f"Duplicate of existing document '{existing.original_filename}' in this workspace.",
            )

        document_id = uuid.uuid4()
        safe_name = sanitize_filename(original_filename)
        storage_uri = self.storage.save_pdf(workspace_id, document_id, content)

        doc = self.doc_repo.create(
            document_id=document_id,
            workspace_id=workspace_id,
            filename=safe_name,
            original_filename=original_filename[:255],
            content_type=(content_type or "application/pdf")[:100],
            file_size_bytes=len(content),
            sha256_hash=validation.sha256_hash,
            storage_uri=storage_uri,
            page_count=validation.page_count,
            status="QUEUED",
        )
        job = self.job_repo.create(
            document_id=doc.id,
            workspace_id=workspace_id,
            max_retries=self.settings.JOB_MAX_RETRIES,
            stage="INGEST",
            status="QUEUED",
        )
        self.db.commit()

        logger.info(
            "Document ingested and queued",
            extra={
                "extra_fields": {
                    "workspace_id": str(workspace_id),
                    "document_id": str(doc.id),
                    "job_id": str(job.id),
                    "page_count": doc.page_count,
                }
            },
        )
        return DocumentUploadItemResult(
            filename=original_filename,
            status="queued",
            document_id=doc.id,
            job_id=job.id,
            sha256_hash=doc.sha256_hash,
            page_count=doc.page_count,
        )
