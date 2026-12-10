import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import (
    REQUIRES_DOCUMENT_PROCESS,
    REQUIRES_DOCUMENT_READ,
    WorkspaceContext,
    get_worker,
)
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.repositories.audit_repo import AuditRepository
from app.repositories.job_repo import JobRepository
from app.schemas.common import PaginatedResponse
from app.schemas.job import ProcessingJobRead
from app.workers.job_worker import BoundedJobWorker

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=PaginatedResponse[ProcessingJobRead])
def list_jobs(
    status_filter: str | None = Query(default=None, alias="status"),
    document_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_READ),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ProcessingJobRead]:
    repo = JobRepository(db)
    items, total = repo.list_jobs(
        ctx.workspace_id,
        status=status_filter,
        document_id=document_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse[ProcessingJobRead](
        items=[ProcessingJobRead.model_validate(j) for j in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{job_id}", response_model=ProcessingJobRead)
def get_job_status(
    job_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_READ),
    db: Session = Depends(get_db),
) -> ProcessingJobRead:
    repo = JobRepository(db)
    job = repo.get_by_id(ctx.workspace_id, job_id)
    if job is None:
        raise NotFoundError(f"Processing job '{job_id}' not found in workspace.")
    return ProcessingJobRead.model_validate(job)


@router.post("/{job_id}/retry", response_model=ProcessingJobRead, status_code=status.HTTP_202_ACCEPTED)
def retry_job(
    job_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(REQUIRES_DOCUMENT_PROCESS),
    db: Session = Depends(get_db),
    worker: BoundedJobWorker = Depends(get_worker),
) -> ProcessingJobRead:
    job = worker.retry_job(db, ctx.workspace_id, job_id)
    AuditRepository(db).record(
        action="job.retried",
        resource_type="processing_job",
        resource_id=str(job.id),
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        outcome="success",
        details={"document_id": str(job.document_id)},
    )
    db.commit()
    return ProcessingJobRead.model_validate(job)
