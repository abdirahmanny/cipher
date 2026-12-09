import uuid

from app.core.config import Settings
from app.repositories.compliance_repo import ComplianceRepository
from app.repositories.document_repo import DocumentRepository
from app.repositories.job_repo import JobRepository
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import LocalStorageBackend
from app.services.pipeline.orchestrator import DocumentPipelineOrchestrator
from app.workers.job_worker import BoundedJobWorker
from tests.conftest import make_digital_pdf_bytes


def test_end_to_end_pipeline_and_idempotent_reprocessing(db_session, test_settings: Settings):
    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    storage = LocalStorageBackend(test_settings.storage_path)
    ingestion = IngestionService(db_session, test_settings, storage)

    bundled_pdf = make_digital_pdf_bytes([
        [
            "SUPPLIER DATA FORM",
            "Document ID: SDF-PIPE-001",
            "Organization: Horizon Synthetic Materials",
            "Vendor Name: Horizon Synthetic Materials",
            "Effective Date: 2026-01-15",
            "Expiration Date: 2028-01-15",
            "Approved By: Hannah Brooks",
            "Facility Address: 100 Park Ave",
            "Page 1 of 1",
        ],
        [
            "CERTIFICATE OF ANALYSIS",
            "Document ID: COA-PIPE-002",
            "Organization: Horizon Synthetic Materials",
            "Manufacturer: Horizon Plant West",
            "Effective Date: 2020-01-15",
            "Expiration Date: 2023-01-15",
            "Approved By: Dr. Samuel Ortiz",
            "Lot Number: LOT-99 | Assay Purity: 99.9%",
            "Page 1 of 1",
        ],
    ])

    up = ingestion.ingest_pdf(
        workspace_id=ws_id,
        original_filename="bundled.pdf",
        content_type="application/pdf",
        content=bundled_pdf,
    )
    assert up.status == "queued" and up.job_id and up.document_id

    orchestrator = DocumentPipelineOrchestrator(db_session, test_settings, storage)
    job = orchestrator.run_job(up.job_id)
    assert job.status == "SUCCEEDED"
    assert job.stage == "COMPLETE"

    doc_repo = DocumentRepository(db_session)
    comp_repo = ComplianceRepository(db_session)
    pages, page_total = doc_repo.list_pages(ws_id, up.document_id)
    segments = doc_repo.list_segments(ws_id, up.document_id)
    metadata = doc_repo.list_metadata(ws_id, up.document_id)
    findings, finding_total = comp_repo.list_findings(ws_id, document_id=up.document_id)

    assert page_total == 2
    assert len(segments) == 2
    assert segments[0].doc_type == "supplier_data_form"
    assert segments[1].doc_type == "certificate_of_analysis"
    assert len(metadata) == 2
    assert finding_total >= 1
    assert any(f.rule_key == "EXPIRED_DOCUMENT" for f in findings)

    # Re-run on a second job for the same document -> must NOT duplicate pages/segments/findings
    job2 = JobRepository(db_session).create(document_id=up.document_id, workspace_id=ws_id)
    db_session.commit()
    orchestrator.run_job(job2.id)

    _, page_total_2 = doc_repo.list_pages(ws_id, up.document_id)
    segments_2 = doc_repo.list_segments(ws_id, up.document_id)
    _, finding_total_2 = comp_repo.list_findings(ws_id, document_id=up.document_id)
    assert page_total_2 == 2
    assert len(segments_2) == 2
    assert finding_total_2 == finding_total


def test_pipeline_failure_records_error_and_startup_recovery(
    db_session_factory,
    test_settings: Settings,
):
    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    storage = LocalStorageBackend(test_settings.storage_path)

    db = db_session_factory()
    try:
        doc_repo = DocumentRepository(db)
        job_repo = JobRepository(db)
        # Create a document pointing to a non-existent storage file to trigger failure
        doc = doc_repo.create(
            document_id=uuid.uuid4(),
            workspace_id=ws_id,
            filename="missing.pdf",
            original_filename="missing.pdf",
            content_type="application/pdf",
            file_size_bytes=100,
            sha256_hash="b" * 64,
            storage_uri=f"{ws_id}/{uuid.uuid4()}/original.pdf",
            page_count=1,
            status="QUEUED",
        )
        failed_job = job_repo.create(document_id=doc.id, workspace_id=ws_id, max_retries=2)

        # Also simulate an orphaned RUNNING job from a prior process crash
        doc2 = doc_repo.create(
            document_id=uuid.uuid4(),
            workspace_id=ws_id,
            filename="orphaned.pdf",
            original_filename="orphaned.pdf",
            content_type="application/pdf",
            file_size_bytes=100,
            sha256_hash="c" * 64,
            storage_uri=f"{ws_id}/{uuid.uuid4()}/original.pdf",
            page_count=1,
            status="PROCESSING",
        )
        orphaned_job = job_repo.create(
            document_id=doc2.id,
            workspace_id=ws_id,
            max_retries=2,
            stage="EXTRACT",
            status="RUNNING",
        )
        db.commit()

        orchestrator = DocumentPipelineOrchestrator(db, test_settings, storage)
        res_job = orchestrator.run_job(failed_job.id)
        assert res_job.status == "FAILED"
        assert res_job.error_message is not None
        assert res_job.error_trace is not None
        orphaned_id = orphaned_job.id
    finally:
        db.close()

    # Run startup recovery with auto-recovery disabled to verify INTERRUPTED state
    test_settings.AUTO_RECOVER_INTERRUPTED_JOBS = False
    worker = BoundedJobWorker(db_session_factory, test_settings, storage)
    try:
        summary = worker.recover_interrupted_jobs()
        assert summary["interrupted_found"] == 1
        db_check = db_session_factory()
        try:
            recovered = JobRepository(db_check).get_by_id(ws_id, orphaned_id)
            assert recovered is not None
            assert recovered.status == "INTERRUPTED"
        finally:
            db_check.close()
    finally:
        worker.shutdown(wait=True)
