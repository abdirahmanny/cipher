import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Lock

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.core.metrics import get_telemetry
from app.models.job import ProcessingJob
from app.repositories.document_repo import DocumentRepository
from app.repositories.job_repo import JobRepository
from app.services.ingestion.storage import LocalStorageBackend
from app.services.ocr.factory import get_ocr_manager
from app.services.pipeline.orchestrator import DocumentPipelineOrchestrator

logger = get_logger(__name__)


class BoundedJobWorker:
    """Bounded in-process background worker backed by PostgreSQL job records."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        settings: Settings,
        storage: LocalStorageBackend,
    ) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self.storage = storage
        self._executor = ThreadPoolExecutor(
            max_workers=settings.WORKER_MAX_CONCURRENCY,
            thread_name_prefix="cipher-worker",
        )
        self._lock = Lock()
        self._in_flight: dict[uuid.UUID, Future] = {}

    def submit_job(self, job_id: uuid.UUID, *, delay_seconds: float = 0.0) -> bool:
        """Enqueue job_id onto bounded ThreadPoolExecutor idempotently with optional retry backoff."""
        with self._lock:
            existing = self._in_flight.get(job_id)
            if existing is not None and not existing.done():
                return False
            future = self._executor.submit(self._execute_job, job_id, delay_seconds)
            self._in_flight[job_id] = future
            future.add_done_callback(lambda _f: self._cleanup_future(job_id))
            return True

    def _cleanup_future(self, job_id: uuid.UUID) -> None:
        with self._lock:
            self._in_flight.pop(job_id, None)

    def _execute_job(self, job_id: uuid.UUID, delay_seconds: float = 0.0) -> None:
        if delay_seconds > 0:
            time.sleep(delay_seconds)
        db = self.session_factory()
        try:
            job_repo = JobRepository(db)
            doc_repo = DocumentRepository(db)
            job = job_repo.get_by_id_unscoped(job_id)
            if job is None:
                return
            doc = doc_repo.get_by_id(job.workspace_id, job.document_id)
            if doc is None:
                job.status = "FAILED"
                job.error_message = "Target document was deleted before processing executed."
                job.completed_at = datetime.now(UTC)
                db.commit()
                get_telemetry().record_job_outcome("FAILED")
                return
            orchestrator = DocumentPipelineOrchestrator(db, self.settings, self.storage)
            orchestrator.run_job(job_id)
        finally:
            db.close()

    def recover_interrupted_jobs(self) -> dict[str, int]:
        """Recover orphaned RUNNING or QUEUED jobs on application startup."""
        db = self.session_factory()
        interrupted_count = 0
        requeued_count = 0
        try:
            job_repo = JobRepository(db)
            doc_repo = DocumentRepository(db)

            running_jobs = job_repo.list_by_status(["RUNNING"])
            for job in running_jobs:
                interrupted_count += 1
                doc = doc_repo.get_by_id(job.workspace_id, job.document_id)
                if self.settings.AUTO_RECOVER_INTERRUPTED_JOBS and job.retry_count < job.max_retries:
                    job.retry_count += 1
                    job.status = "QUEUED"
                    job.stage = "INDEX_FORCE" if job.stage == "INDEX" else "INGEST"
                    job.error_message = "Recovered after interrupted worker shutdown."
                    if doc is not None:
                        if job.stage == "INDEX_FORCE":
                            doc.indexing_status = "QUEUED"
                            doc.indexing_error = None
                        else:
                            doc.status = "QUEUED"
                            doc.error_message = None
                    requeued_count += 1
                else:
                    job.status = "INTERRUPTED"
                    job.error_message = "Interrupted by worker shutdown/restart; retry limit reached or auto-recovery disabled."
                    if doc is not None:
                        if job.stage == "INDEX":
                            doc.indexing_status = "FAILED"
                            doc.indexing_error = job.error_message
                        else:
                            doc.status = "FAILED"
                            doc.error_message = job.error_message
            db.commit()

            queued_jobs = job_repo.list_by_status(["QUEUED"])
            for job in queued_jobs:
                self.submit_job(job.id)

            if interrupted_count or queued_jobs:
                logger.info(
                    "Startup job recovery completed",
                    extra={
                        "extra_fields": {
                            "interrupted_found": interrupted_count,
                            "requeued_from_interrupted": requeued_count,
                            "queued_submitted": len(queued_jobs),
                        }
                    },
                )
            return {
                "interrupted_found": interrupted_count,
                "requeued_from_interrupted": requeued_count,
                "queued_submitted": len(queued_jobs),
            }
        finally:
            db.close()

    def retry_job(
        self,
        db: Session,
        workspace_id: uuid.UUID,
        job_id: uuid.UUID,
    ) -> ProcessingJob:
        job_repo = JobRepository(db)
        doc_repo = DocumentRepository(db)
        job = job_repo.get_by_id(workspace_id, job_id)
        if job is None:
            raise NotFoundError(f"Job {job_id} not found in workspace")

        if job.status in ("QUEUED", "RUNNING"):
            raise ConflictError(f"Job {job_id} is already '{job.status}'")

        if job.status not in ("FAILED", "INTERRUPTED"):
            raise ValidationError(f"Only FAILED or INTERRUPTED jobs can be retried (status={job.status})")

        if job.retry_count >= job.max_retries:
            raise ValidationError(
                f"Job {job_id} has reached max retries ({job.max_retries}). Use document reprocess to start a new job."
            )

        job.retry_count += 1
        job.status = "QUEUED"
        job.stage = "INGEST"
        job.error_message = None
        job.error_trace = None
        job.completed_at = None

        doc = doc_repo.get_by_id(workspace_id, job.document_id)
        if doc is not None:
            doc.status = "QUEUED"
            doc.error_message = None

        db.commit()
        db.refresh(job)
        backoff_s = min(
            30.0,
            float(self.settings.JOB_RETRY_BACKOFF_SECONDS) * (2 ** max(0, job.retry_count - 1)),
        )
        self.submit_job(job.id, delay_seconds=backoff_s)
        return job

    def reconcile_stale_jobs(self, *, max_age_minutes: int = 30) -> int:
        """Mark long-running RUNNING jobs with no live executor future as INTERRUPTED."""
        cutoff = datetime.now(UTC) - timedelta(minutes=max(1, max_age_minutes))
        db = self.session_factory()
        reconciled = 0
        try:
            job_repo = JobRepository(db)
            doc_repo = DocumentRepository(db)
            with self._lock:
                live_ids = {jid for jid, fut in self._in_flight.items() if not fut.done()}
            for job in job_repo.list_by_status(["RUNNING"]):
                started = job.started_at or job.created_at
                if started.tzinfo is None:
                    started = started.replace(tzinfo=UTC)
                if job.id not in live_ids and started < cutoff:
                    job.status = "INTERRUPTED"
                    job.error_message = (
                        f"Stale RUNNING job exceeded {max_age_minutes}m timeout without active worker future."
                    )
                    job.completed_at = datetime.now(UTC)
                    doc = doc_repo.get_by_id(job.workspace_id, job.document_id)
                    if doc is not None and doc.status in ("QUEUED", "PROCESSING"):
                        doc.status = "FAILED"
                        doc.error_message = job.error_message
                    reconciled += 1
                    get_telemetry().record_job_outcome("INTERRUPTED")
            if reconciled:
                db.commit()
            return reconciled
        finally:
            db.close()

    def active_count(self) -> int:
        with self._lock:
            return sum(1 for f in self._in_flight.values() if not f.done())

    def shutdown(self, wait: bool = True) -> None:
        self._executor.shutdown(wait=wait)
        get_ocr_manager().unload_all()
