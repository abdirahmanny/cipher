import uuid
from datetime import date

from app.core.config import Settings
from app.models.document import Document, DocumentMetadata, DocumentSegment
from app.services.classification.service import ClassificationService
from app.services.compliance.service import ComplianceService
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import LocalStorageBackend
from app.services.llm.mock_provider import MockLLMProvider
from app.services.metadata.service import MetadataExtractionService
from app.services.pipeline.orchestrator import DocumentPipelineOrchestrator
from app.services.rag.service import RAGService
from app.services.retrieval.service import SemanticRetrievalService
from tests.conftest import make_digital_pdf_bytes
from tests.test_keyword_and_metadata_retrieval import DeterministicTestEmbeddingProvider


def test_sds_and_revision_notice_classify_without_false_tie() -> None:
    clf = ClassificationService()

    sds = clf.classify_segment([
        (
            1,
            "SAFETY DATA SHEET\n"
            "Section 1. Identification\n"
            "Section 2. Hazard Identification\n"
            "Section 4. First Aid Measures\n"
            "Section 8. Exposure Controls / Personal Protection",
        )
    ])
    assert sds.doc_type == "safety_data_sheet"
    assert sds.needs_review is False

    rev = clf.classify_segment([
        (
            1,
            "DOCUMENT REVISION NOTICE\n"
            "Supersedes: Rev 1\n"
            "Change Summary: Updated HPLC specification\n"
            "Effective Date: 2026-04-01",
        )
    ])
    assert rev.doc_type == "revision_notice"
    assert rev.needs_review is False


def test_metadata_extraction_handles_ocr_period_delimiters() -> None:
    extractor = MetadataExtractionService()
    bundle = extractor.extract_for_segment([
        (
            1,
            "SAFETY DATA SHEET\n"
            "Document ID. SDS-P5-0055\n"
            "Organization. Helios Chemical Supply\n"
            "Effective Date. 2026-02-15\n"
            "Approved By. Dr. Priya Nair",
        )
    ])
    assert bundle.doc_identifier == "SDS-P5-0055"
    assert bundle.organization == "Helios Chemical Supply"
    assert bundle.approval_info == "Dr. Priya Nair"


def test_compliance_expired_vs_overdue_mutual_exclusion_and_address_guard(
    db_session,
    test_settings: Settings,
) -> None:
    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    doc = Document(
        id=uuid.uuid4(),
        workspace_id=ws_id,
        filename="expired_clean.pdf",
        original_filename="expired_clean.pdf",
        content_type="application/pdf",
        file_size_bytes=120,
        sha256_hash="b" * 64,
        storage_uri="x/expired_clean/original.pdf",
        page_count=1,
        status="PROCESSING",
    )
    db_session.add(doc)
    db_session.flush()

    seg = DocumentSegment(
        id=uuid.uuid4(),
        document_id=doc.id,
        workspace_id=ws_id,
        segment_index=1,
        start_page=1,
        end_page=1,
        doc_type="certificate_of_analysis",
        classification_confidence=0.9,
        classification_rationale="Header match",
        classification_evidence=[],
        boundary_confidence=1.0,
        boundary_evidence=[],
        needs_review=False,
    )
    db_session.add(seg)
    db_session.flush()

    # Expired document with no review_date must NOT also raise effective-date age OVERDUE_REVIEW
    meta_exp = DocumentMetadata(
        id=uuid.uuid4(),
        document_id=doc.id,
        segment_id=seg.id,
        workspace_id=ws_id,
        doc_identifier="VC-EXP-100",
        vendor_name="Aetheris Bio",
        effective_date=date(2020, 1, 1),
        expiration_date=date(2022, 1, 1),
        review_date=None,
        approval_info="QA Director",
        field_details={
            "doc_identifier": {"value": "VC-EXP-100", "validation_status": "valid", "source_page": 1},
            "vendor_name": {"value": "Aetheris Bio", "validation_status": "valid", "source_page": 1},
            "effective_date": {"value": "2020-01-01", "validation_status": "valid", "source_page": 1},
            "expiration_date": {"value": "2022-01-01", "validation_status": "valid", "source_page": 1},
            "approval_info": {"value": "QA Director", "validation_status": "valid", "source_page": 1},
        },
        validation_status="valid",
        validation_errors=[],
    )
    db_session.add(meta_exp)
    db_session.flush()

    engine = ComplianceService(db_session, test_settings)
    keys = {
        f.rule_key
        for f in engine.evaluate_document(
            workspace_id=ws_id,
            document_id=doc.id,
            segments=[seg],
            metadata_by_segment={seg.id: meta_exp},
            reference_date=date(2026, 12, 8),
        )
    }
    assert "EXPIRED_DOCUMENT" in keys
    assert "OVERDUE_REVIEW" not in keys

    # Street-address string in organization must NOT satisfy organization_or_vendor requirement
    meta_addr = DocumentMetadata(
        id=uuid.uuid4(),
        document_id=doc.id,
        segment_id=seg.id,
        workspace_id=ws_id,
        doc_identifier="VC-ADDR-1",
        organization="1200 Harbor Way Suite 400",
        effective_date=date(2026, 1, 1),
        expiration_date=date(2028, 1, 1),
        approval_info="QA Lead",
        field_details={
            "doc_identifier": {"value": "VC-ADDR-1", "validation_status": "valid", "source_page": 1},
            "organization": {"value": "1200 Harbor Way Suite 400", "validation_status": "valid", "source_page": 1},
            "effective_date": {"value": "2026-01-01", "validation_status": "valid", "source_page": 1},
            "expiration_date": {"value": "2028-01-01", "validation_status": "valid", "source_page": 1},
            "approval_info": {"value": "QA Lead", "validation_status": "valid", "source_page": 1},
        },
        validation_status="valid",
        validation_errors=[],
    )
    addr_keys = {
        f.rule_key
        for f in engine.evaluate_document(
            workspace_id=ws_id,
            document_id=doc.id,
            segments=[seg],
            metadata_by_segment={seg.id: meta_addr},
            reference_date=date(2026, 12, 8),
        )
    }
    assert "MISSING_REQUIRED_METADATA" in addr_keys


def test_exact_id_keyword_priority_and_missing_id_abstention(
    db_session,
    test_settings: Settings,
) -> None:
    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    storage = LocalStorageBackend(test_settings.storage_path)
    emb = DeterministicTestEmbeddingProvider()
    ingest = IngestionService(db_session, test_settings, storage)
    orch = DocumentPipelineOrchestrator(db_session, test_settings, storage, embedding_provider=emb)

    # Doc A: boilerplate rich on assay purity without target lot code
    up_a = ingest.ingest_pdf(
        workspace_id=ws_id,
        original_filename="distractor_coa.pdf",
        content_type="application/pdf",
        content=make_digital_pdf_bytes([
            [
                "CERTIFICATE OF ANALYSIS",
                "Document ID: COA-DIST-001",
                "Organization: Generic Excipients Corp",
                "Assay Purity HPLC result testing pharmaceutical excipient compliance batch summary.",
                "Effective Date: 2026-01-01",
                "Approved By: QA Reviewer",
            ]
        ]),
    )
    # Doc B: contains specific Lot number inside body text
    up_b = ingest.ingest_pdf(
        workspace_id=ws_id,
        original_filename="target_lot_coa.pdf",
        content_type="application/pdf",
        content=make_digital_pdf_bytes([
            [
                "CERTIFICATE OF ANALYSIS",
                "Document ID: COA-TARG-002",
                "Organization: NovaBiologics Labs",
                "Lot Number: LOT-P5-2084 | Assay Purity (HPLC): 99.85%",
                "Effective Date: 2026-02-01",
                "Approved By: Dr. Vance",
            ]
        ]),
    )
    db_session.commit()
    assert up_a.job_id is not None and up_b.job_id is not None
    orch.run_job(up_a.job_id)
    orch.run_job(up_b.job_id)
    doc_b_id = up_b.document_id

    ret = SemanticRetrievalService(db_session, test_settings, embedding_provider=emb)
    kw_res = ret.search(
        workspace_id=ws_id,
        query="What assay purity is reported for LOT-P5-2084?",
        strategy="keyword",
        top_k=5,
        min_similarity=0.0,
        use_cache=False,
    )
    assert kw_res.results
    assert kw_res.results[0].document_id == doc_b_id

    rag = RAGService(db_session, test_settings, embedding_provider=emb, llm_provider=MockLLMProvider())
    missing = rag.answer_question(
        workspace_id=ws_id,
        question="What is the assay purity for non-existent document COA-ZZZ-9999?",
        strategy="hybrid_rrf",
        top_k=5,
        persist=False,
    )
    assert missing.answer_status == "insufficient_evidence"
    assert missing.citations == []
