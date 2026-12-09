import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_storage, get_worker, get_workspace_id
from app.core.config import Settings
from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.repositories.compliance_repo import ComplianceRepository
from app.repositories.document_repo import DocumentRepository
from app.repositories.job_repo import JobRepository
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
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import LocalStorageBackend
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
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    storage: LocalStorageBackend = Depends(get_storage),
    worker: BoundedJobWorker = Depends(get_worker),
) -> DocumentUploadResponse:
    if not files:
        raise ValidationError("At least one PDF file must be provided.")

    ingestion = IngestionService(db, settings, storage)
    results: list[DocumentUploadItemResult] = []

    for upload in files:
        raw_bytes = await _read_bounded_upload(upload, settings.max_upload_size_bytes)
        res = ingestion.ingest_pdf(
            workspace_id=workspace_id,
            original_filename=upload.filename or "document.pdf",
            content_type=upload.content_type,
            content=raw_bytes,
        )
        if res.status == "queued" and res.job_id is not None:
            worker.submit_job(res.job_id)
        results.append(res)

    return DocumentUploadResponse(workspace_id=workspace_id, results=results)


@router.get("", response_model=PaginatedResponse[DocumentRead])
def list_documents(
    status_filter: str | None = Query(default=None, alias="status"),
    doc_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DocumentRead]:
    repo = DocumentRepository(db)
    items, total = repo.list_documents(
        workspace_id,
        status=status_filter,
        doc_type=doc_type,
        search=search,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse[DocumentRead](
        items=[DocumentRead.model_validate(d) for d in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{document_id}", response_model=DocumentDetailRead)
def get_document_details(
    document_id: uuid.UUID,
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
) -> DocumentDetailRead:
    doc_repo = DocumentRepository(db)
    job_repo = JobRepository(db)
    comp_repo = ComplianceRepository(db)

    doc = doc_repo.get_by_id(workspace_id, document_id)
    if doc is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")

    latest_job = job_repo.get_latest_for_document(workspace_id, document_id)
    seg_count = doc_repo.count_segments(workspace_id, document_id)
    finding_count = comp_repo.count_findings_for_document(workspace_id, document_id)

    base = DocumentRead.model_validate(doc).model_dump()
    return DocumentDetailRead(
        **base,
        storage_uri=doc.storage_uri,
        segment_count=seg_count,
        finding_count=finding_count,
        latest_job_id=latest_job.id if latest_job else None,
        latest_job_status=latest_job.status if latest_job else None,
        latest_job_stage=latest_job.stage if latest_job else None,
    )


@router.get("/{document_id}/pages", response_model=PaginatedResponse[DocumentPageRead])
def get_document_pages(
    document_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DocumentPageRead]:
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
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
) -> list[DocumentSegmentRead]:
    doc_repo = DocumentRepository(db)
    if doc_repo.get_by_id(workspace_id, document_id) is None:
        raise NotFoundError(f"Document '{document_id}' not found in workspace.")
    segments = doc_repo.list_segments(workspace_id, document_id)
    return [DocumentSegmentRead.model_validate(s) for s in segments]


@router.get("/{document_id}/metadata", response_model=list[DocumentMetadataRead])
def get_document_metadata(
    document_id: uuid.UUID,
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
) -> list[DocumentMetadataRead]:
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
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
) -> ComplianceFindingsListResponse:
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
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    worker: BoundedJobWorker = Depends(get_worker),
) -> ProcessingJobRead:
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
    db.commit()
    db.refresh(new_job)
    worker.submit_job(new_job.id)
    return ProcessingJobRead.model_validate(new_job)
