import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import (
    REQUIRES_COMPLIANCE_READ,
    REQUIRES_DOCUMENT_DELETE,
    REQUIRES_DOCUMENT_PROCESS,
    REQUIRES_DOCUMENT_READ,
    REQUIRES_DOCUMENT_UPLOAD,
    WorkspaceContext,
    get_app_settings,
    get_storage,
    get_worker,
)
from app.core.cache import get_cache_registry
from app.core.config import Settings
from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.repositories.audit_repo import AuditRepository
from app.repositories.compliance_repo import ComplianceRepository
from app.repositories.document_repo import DocumentRepository
from app.repositories.job_repo import JobRepository
from app.repositories.rag_repo import ChunkRepository
from app.schemas.common import PaginatedResponse
from app.schemas.compliance import ComplianceFindingRead, ComplianceFindingsListResponse
from app.schemas.document import (
    DocumentDetailRead,
    DocumentMetadataRead,
    DocumentPageRead,
    DocumentRead,
    DocumentSegmentRead,
    DocumentUploadItemResult,
    DocumentUploadResponse,
)
from app.schemas.job import ProcessingJobRead
from app.schemas.rag import DocumentChunkRead, DocumentIndexingStatusRead
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import LocalStorageBackend, sanitize_filename
from app.workers.job_worker import BoundedJobWorker

router = APIRouter(prefix="/documents", tags=["documents"])


async def _read_bounded_upload(upload: UploadFile, max_bytes: int) -> bytes:
    """Read upload in chunks with a hard cap (+1 byte) to reject oversized files without OOM."""
    chunks: list[bytes] = []
    total = 0
    cap = max_bytes + 1
    while True:
        chunk = await upload.read(min(1024 * 1024, cap - total))
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
        if total >= cap:
            break
    return b"".join(chunks)


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_documents(
    files: list[UploadFile] = File(...),
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_UPLOAD),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    storage: LocalStorageBackend = Depends(get_storage),
    worker: BoundedJobWorker = Depends(get_worker),
) -> DocumentUploadResponse:
    if not files:
        raise ValidationError("At least one PDF file must be provided.")

    workspace_id = ctx.workspace_id
    ingestion = IngestionService(db, settings, storage)
    audit_repo = AuditRepository(db)
    results: list[DocumentUploadItemResult] = []

    for upload in files:
        raw_bytes = await _read_bounded_upload(upload, settings.max_upload_size_bytes)
        res = ingestion.ingest_pdf(
            workspace_id=workspace_id,
            original_filename=upload.filename or "document.pdf",
            content_type=upload.content_type,
            content=raw_bytes,
        )
        audit_repo.record(
            action="document.uploaded",
            resource_type="document",
            resource_id=str(res.document_id) if res.document_id else None,
            workspace_id=workspace_id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            outcome="success" if res.status in ("queued", "duplicate") else "failure",
            details={
                "filename": res.filename,
                "ingest_status": res.status,
                "error": res.error,
            },
        )
        if res.status == "queued" and res.job_id is not None:
            worker.submit_job(res.job_id)
        results.append(res)

    db.commit()
    get_cache_registry().invalidate_workspace(workspace_id)
    return DocumentUploadResponse(workspace_id=workspace_id, results=results)


@router.get("", response_model=PaginatedResponse[DocumentRead])
def list_documents(
    status_filter: str | None = Query(default=None, alias="status"),
    indexing_status: str | None = Query(default=None),
    doc_type: str | None = Query(default=None),
    compliance_status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_READ),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DocumentRead]:
    workspace_id = ctx.workspace_id
    repo = DocumentRepository(db)
    items, total = repo.list_documents(
        workspace_id,
        status=status_filter,
        indexing_status=indexing_status,
        doc_type=doc_type,
        compliance_status=compliance_status,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
    )
    summaries = repo.get_batch_summaries(workspace_id, [d.id for d in items])
    enriched: list[DocumentRead] = []
    for d in items:
        s = summaries.get(d.id, {})
        base = DocumentRead.model_validate(d).model_dump()
        base.update(
            {
                "title": s.get("title"),
                "doc_type": s.get("doc_type"),
                "doc_identifier": s.get("doc_identifier"),
                "revision_number": s.get("revision_number"),
                "open_finding_count": s.get("open_finding_count", 0),
                "high_severity_finding_count": s.get("high_severity_finding_count", 0),
            }
        )
        enriched.append(DocumentRead(**base))
    return PaginatedResponse[DocumentRead](
        items=enriched,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{document_id}", response_model=DocumentDetailRead)
def get_document_details(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_READ),
    db: Session = Depends(get_db),
) -> DocumentDetailRead:
    workspace_id = ctx.workspace_id
    doc_repo = DocumentRepository(db)
    job_repo = JobRepository(db)
    comp_repo = ComplianceRepository(db)

    doc = doc_repo.get_by_id(workspace_id, document_id)
    if doc is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")

    latest_job = job_repo.get_latest_for_document(workspace_id, document_id)
    seg_count = doc_repo.count_segments(workspace_id, document_id)
    finding_count = comp_repo.count_findings_for_document(workspace_id, document_id)
    summaries = doc_repo.get_batch_summaries(workspace_id, [document_id])
    s = summaries.get(document_id, {})

    base = DocumentRead.model_validate(doc).model_dump()
    base.update(s)
    return DocumentDetailRead(
        **base,
        storage_uri=doc.storage_uri,
        segment_count=seg_count,
        finding_count=finding_count,
        latest_job_id=latest_job.id if latest_job else None,
        latest_job_status=latest_job.status if latest_job else None,
        latest_job_stage=latest_job.stage if latest_job else None,
    )


@router.get("/{document_id}/file")
def download_document_file(
    document_id: uuid.UUID,
    download: bool = Query(default=False),
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_READ),
    db: Session = Depends(get_db),
    storage: LocalStorageBackend = Depends(get_storage),
) -> Response:
    """Authorization-protected PDF streaming endpoint for PDF.js inspection and downloads."""
    doc_repo = DocumentRepository(db)
    doc = doc_repo.get_by_id(ctx.workspace_id, document_id)
    if doc is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")
    raw_pdf = storage.read_bytes(doc.storage_uri)
    safe_name = sanitize_filename(doc.original_filename)
    disposition = "attachment" if download else "inline"
    return Response(
        content=raw_pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=300",
        },
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID,
    response: Response,
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_DELETE),
    db: Session = Depends(get_db),
    storage: LocalStorageBackend = Depends(get_storage),
) -> Response:
    """Owner-only deletion removing DB rows cleanly and purging private stored PDF."""
    doc_repo = DocumentRepository(db)
    doc = doc_repo.get_by_id(ctx.workspace_id, document_id)
    if doc is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")

    latest = JobRepository(db).get_latest_for_document(ctx.workspace_id, document_id)
    if latest and latest.status == "RUNNING":
        raise ConflictError("Cannot delete document while a background job is actively running.")

    storage_uri = doc.storage_uri
    filename = doc.original_filename
    doc_repo.delete_document(ctx.workspace_id, document_id)
    AuditRepository(db).record(
        action="document.deleted",
        resource_type="document",
        resource_id=str(document_id),
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        outcome="success",
        details={"filename": filename},
    )
    db.commit()
    storage.delete_object(storage_uri)
    get_cache_registry().invalidate_workspace(ctx.workspace_id)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/{document_id}/pages", response_model=PaginatedResponse[DocumentPageRead])
def get_document_pages(
    document_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_READ),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DocumentPageRead]:
    workspace_id = ctx.workspace_id
    doc_repo = DocumentRepository(db)
    if doc_repo.get_by_id(workspace_id, document_id) is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")

    pages, total = doc_repo.list_pages(workspace_id, document_id, limit=limit, offset=offset)
    return PaginatedResponse[DocumentPageRead](
        items=[DocumentPageRead.model_validate(p) for p in pages],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{document_id}/segments", response_model=list[DocumentSegmentRead])
def get_document_segments(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_READ),
    db: Session = Depends(get_db),
) -> list[DocumentSegmentRead]:
    workspace_id = ctx.workspace_id
    doc_repo = DocumentRepository(db)
    if doc_repo.get_by_id(workspace_id, document_id) is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")
    segments = doc_repo.list_segments(workspace_id, document_id)
    return [DocumentSegmentRead.model_validate(s) for s in segments]


@router.get("/{document_id}/metadata", response_model=list[DocumentMetadataRead])
def get_document_metadata(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_READ),
    db: Session = Depends(get_db),
) -> list[DocumentMetadataRead]:
    workspace_id = ctx.workspace_id
    doc_repo = DocumentRepository(db)
    if doc_repo.get_by_id(workspace_id, document_id) is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")
    records = doc_repo.list_metadata(workspace_id, document_id)
    return [DocumentMetadataRead.model_validate(m) for m in records]


@router.get("/{document_id}/findings", response_model=ComplianceFindingsListResponse)
def get_document_findings(
    document_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(REQUIRES_COMPLIANCE_READ),
    db: Session = Depends(get_db),
) -> ComplianceFindingsListResponse:
    workspace_id = ctx.workspace_id
    doc_repo = DocumentRepository(db)
    if doc_repo.get_by_id(workspace_id, document_id) is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")
    comp_repo = ComplianceRepository(db)
    items, total = comp_repo.list_findings(
        workspace_id, document_id=document_id, limit=limit, offset=offset
    )
    return ComplianceFindingsListResponse(
        items=[ComplianceFindingRead.model_validate(f) for f in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/{document_id}/reprocess", response_model=ProcessingJobRead, status_code=status.HTTP_202_ACCEPTED)
def reprocess_document(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_PROCESS),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    worker: BoundedJobWorker = Depends(get_worker),
) -> ProcessingJobRead:
    workspace_id = ctx.workspace_id
    doc_repo = DocumentRepository(db)
    job_repo = JobRepository(db)
    doc = doc_repo.get_by_id(workspace_id, document_id)
    if doc is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")

    latest = job_repo.get_latest_for_document(workspace_id, document_id)
    if latest and latest.status in ("QUEUED", "RUNNING"):
        raise ConflictError(f"Document '{document_id}' already has an active job ({latest.id}).")

    new_job = job_repo.create(
        document_id=doc.id,
        workspace_id=workspace_id,
        max_retries=settings.JOB_MAX_RETRIES,
        stage="INGEST",
        status="QUEUED",
    )
    doc_repo.update_status(doc, "QUEUED", error_message=None)
    AuditRepository(db).record(
        action="document.reprocessed",
        resource_type="document",
        resource_id=str(doc.id),
        workspace_id=workspace_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        outcome="success",
        details={"job_id": str(new_job.id)},
    )
    db.commit()
    db.refresh(new_job)
    get_cache_registry().invalidate_workspace(workspace_id)
    worker.submit_job(new_job.id)
    return ProcessingJobRead.model_validate(new_job)


@router.post("/{document_id}/index", response_model=ProcessingJobRead, status_code=status.HTTP_202_ACCEPTED)
def index_document(
    document_id: uuid.UUID,
    force: bool = Query(default=False),
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_PROCESS),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    worker: BoundedJobWorker = Depends(get_worker),
) -> ProcessingJobRead:
    workspace_id = ctx.workspace_id
    doc_repo = DocumentRepository(db)
    job_repo = JobRepository(db)
    doc = doc_repo.get_by_id(workspace_id, document_id)
    if doc is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")

    if doc.status not in ("PROCESSED", "NEEDS_REVIEW"):
        raise ValidationError(
            f"Document '{document_id}' must complete Phase 1 extraction before indexing (status={doc.status})."
        )

    latest = job_repo.get_latest_for_document(workspace_id, document_id)
    if latest and latest.status in ("QUEUED", "RUNNING"):
        raise ConflictError(f"Document '{document_id}' already has an active job ({latest.id}).")

    stage = "INDEX_FORCE" if force else "INDEX_ONLY"
    new_job = job_repo.create(
        document_id=doc.id,
        workspace_id=workspace_id,
        max_retries=settings.JOB_MAX_RETRIES,
        stage=stage,
        status="QUEUED",
    )
    doc.indexing_status = "QUEUED"
    doc.indexing_error = None
    AuditRepository(db).record(
        action="document.indexed",
        resource_type="document",
        resource_id=str(doc.id),
        workspace_id=workspace_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        outcome="success",
        details={"force": force, "job_id": str(new_job.id)},
    )
    db.commit()
    db.refresh(new_job)
    get_cache_registry().invalidate_workspace(workspace_id)
    worker.submit_job(new_job.id)
    return ProcessingJobRead.model_validate(new_job)


@router.get("/{document_id}/indexing-status", response_model=DocumentIndexingStatusRead)
def get_document_indexing_status(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_READ),
    db: Session = Depends(get_db),
) -> DocumentIndexingStatusRead:
    workspace_id = ctx.workspace_id
    doc_repo = DocumentRepository(db)
    chunk_repo = ChunkRepository(db)
    doc = doc_repo.get_by_id(workspace_id, document_id)
    if doc is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")

    chunk_count = chunk_repo.count_for_document(workspace_id, document_id)
    sample_chunk = chunk_repo.get_latest_chunk_meta(workspace_id, document_id)
    return DocumentIndexingStatusRead(
        document_id=doc.id,
        extraction_status=doc.status,
        indexing_status=doc.indexing_status,
        indexing_error=doc.indexing_error,
        indexed_at=doc.indexed_at,
        chunk_count=chunk_count,
        embedding_model=sample_chunk.embedding_model if sample_chunk else None,
        embedding_version=sample_chunk.embedding_version if sample_chunk else None,
        chunking_version=sample_chunk.chunking_version if sample_chunk else None,
    )


@router.get("/{document_id}/chunks", response_model=PaginatedResponse[DocumentChunkRead])
def list_document_chunks(
    document_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_READ),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DocumentChunkRead]:
    workspace_id = ctx.workspace_id
    doc_repo = DocumentRepository(db)
    chunk_repo = ChunkRepository(db)
    if doc_repo.get_by_id(workspace_id, document_id) is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")
    chunks, total = chunk_repo.list_by_document(
        workspace_id, document_id, limit=limit, offset=offset
    )
    return PaginatedResponse[DocumentChunkRead](
        items=[DocumentChunkRead.model_validate(c) for c in chunks],
        total=total,
        limit=limit,
        offset=offset,
    )
