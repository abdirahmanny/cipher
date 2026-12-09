import uuid
from pathlib import Path

from app.core.config import Settings
from app.repositories.compliance_repo import ComplianceRepository
from app.repositories.document_repo import DocumentRepository
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import LocalStorageBackend
from app.services.pipeline.orchestrator import DocumentPipelineOrchestrator
from scripts.generate_sample_documents import generate_all


def test_all_sample_documents_process_end_to_end(
    db_session,
    test_settings: Settings,
    tmp_path: Path,
):
    sample_dir = tmp_path / "samples"
    generate_all(sample_dir)

    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    storage = LocalStorageBackend(test_settings.storage_path)
    ingestion = IngestionService(db_session, test_settings, storage)
    orchestrator = DocumentPipelineOrchestrator(db_session, test_settings, storage)
    doc_repo = DocumentRepository(db_session)
    comp_repo = ComplianceRepository(db_session)

    results_by_name = {}
    for pdf_path in sorted(sample_dir.glob("*.pdf")):
        up = ingestion.ingest_pdf(
            workspace_id=ws_id,
            original_filename=pdf_path.name,
            content_type="application/pdf",
            content=pdf_path.read_bytes(),
        )
        assert up.status == "queued" and up.job_id and up.document_id
        job = orchestrator.run_job(up.job_id)
        assert job.status == "SUCCEEDED", f"{pdf_path.name} failed: {job.error_message}"

        pages, _ = doc_repo.list_pages(ws_id, up.document_id)
        segments = doc_repo.list_segments(ws_id, up.document_id)
        findings, _ = comp_repo.list_findings(ws_id, document_id=up.document_id)
        results_by_name[pdf_path.name] = {
            "pages": pages,
            "segments": segments,
            "findings": findings,
        }

    # Verify scanned PDF routed to OCR
    scanned = results_by_name["03_scanned_vendor_certificate.pdf"]
    assert scanned["pages"][0].ocr_used is True
    assert scanned["segments"][0].doc_type == "vendor_certificate"

    # Verify mixed PDF routed page 1 digitally and page 2 via OCR
    mixed = results_by_name["04_mixed_digital_and_scanned_manufacturing.pdf"]
    assert mixed["pages"][0].ocr_used is False
    assert mixed["pages"][1].ocr_used is True
    assert mixed["segments"][0].doc_type == "manufacturing_record"

    # Verify bundled PDF split into 3 distinct documents
    bundled = results_by_name["05_bundled_regulatory_packet.pdf"]
    assert len(bundled["segments"]) == 3
    assert [s.doc_type for s in bundled["segments"]] == [
        "supplier_data_form",
        "certificate_of_analysis",
        "compliance_form",
    ]

    # Verify missing metadata flagged
    missing = results_by_name["06_missing_metadata_compliance_form.pdf"]
    missing_keys = {f.rule_key for f in missing["findings"]}
    assert "MISSING_REQUIRED_METADATA" in missing_keys
    assert "MISSING_APPROVAL_INFO" in missing_keys

    # Verify conflicting metadata flagged
    conflicting = results_by_name["07_conflicting_metadata_coa.pdf"]
    conf_keys = {f.rule_key for f in conflicting["findings"]}
    assert "INCONSISTENT_IDENTIFIERS" in conf_keys
    assert "CONFLICTING_METADATA" in conf_keys

    # Verify expired & overdue review flagged
    expired = results_by_name["08_expired_vendor_certificate.pdf"]
    exp_keys = {f.rule_key for f in expired["findings"]}
    assert "EXPIRED_DOCUMENT" in exp_keys
    assert "OVERDUE_REVIEW" in exp_keys
