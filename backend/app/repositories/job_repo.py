import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.job import ProcessingJob


class JobRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, workspace_id: uuid.UUID, job_id: uuid.UUID) -> ProcessingJob | None:
        stmt = select(ProcessingJob).where(
            ProcessingJob.id == job_id,
            ProcessingJob.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def get_by_id_unscoped(self, job_id: uuid.UUID) -> ProcessingJob | None:
        return self.db.get(ProcessingJob, job_id)

    def get_latest_for_document(
        self, workspace_id: uuid.UUID, document_id: uuid.UUID
    ) -> ProcessingJob | None:
        stmt = (
            select(ProcessingJob)
            .where(
                ProcessingJob.workspace_id == workspace_id,
                ProcessingJob.document_id == document_id,
            )
            .order_by(ProcessingJob.created_at.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def list_jobs(
        self,
        workspace_id: uuid.UUID,
        *,
        status: str | None = None,
        document_id: uuid.UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[ProcessingJob], int]:
        base = select(ProcessingJob).where(ProcessingJob.workspace_id == workspace_id)
        if status:
            base = base.where(ProcessingJob.status == status)
        if document_id:
            base = base.where(ProcessingJob.document_id == document_id)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        stmt = base.order_by(ProcessingJob.created_at.desc()).limit(limit).offset(offset)
        return list(self.db.scalars(stmt).all()), int(total)

    def create(
        self,
        *,
        document_id: uuid.UUID,
        workspace_id: uuid.UUID,
        max_retries: int = 2,
        stage: str = "INGEST",
        status: str = "QUEUED",
    ) -> ProcessingJob:
        job = ProcessingJob(
            document_id=document_id,
            workspace_id=workspace_id,
            stage=stage,
            status=status,
            max_retries=max_retries,
            stage_timings={},
        )
        self.db.add(job)
        self.db.flush()
        return job

    def list_by_status(self, statuses: list[str]) -> list[ProcessingJob]:
        stmt = (
            select(ProcessingJob)
            .where(ProcessingJob.status.in_(statuses))
            .order_by(ProcessingJob.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def mark_running(self, job: ProcessingJob, stage: str) -> ProcessingJob:
        job.status = "RUNNING"
        job.stage = stage
        if job.started_at is None:
            job.started_at = datetime.now(UTC)
        self.db.add(job)
        self.db.flush()
        return job
