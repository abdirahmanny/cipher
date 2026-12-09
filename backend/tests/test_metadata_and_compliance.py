import uuid
from datetime import date

from app.core.config import Settings
from app.models.document import Document, DocumentMetadata, DocumentSegment
from app.services.compliance.service import ComplianceService
from app.services.metadata.service import MetadataExtractionService, parse_date_deterministic


def test_deterministic_date_parsing_handles_ambiguous_and_invalid():
    dt1, st1 = parse_date_deterministic("2026-03-15")
    assert dt1 == date(2026, 3, 15) and st1 == "valid"

    dt2, st2 = parse_date_deterministic("15-Jan-2026")
    assert dt2 == date(2026, 1, 15) and st2 == "valid"

    # Ambiguous MM/DD vs DD/MM
    dt3, st3 = parse_date_deterministic("03/04/2026")
    assert dt3 is None and st3 == "ambiguous"

    # Invalid calendar day
    dt4, st4 = parse_date_deterministic("2026-02-30")
    assert dt4 is None and st4 == "invalid_format"


def test_metadata_extraction_preserves_provenance_and_never_invents_missing():
    extractor = MetadataExtractionService()
    bundle = extractor.extract_for_segment(
        [
            (
                1,
                "CERTIFICATE OF ANALYSIS\n"
                "Document ID: COA-2026-500\n"
                "Organization: NovaBiologics Synthetic Labs\n"
                "Effective Date: 2026-01-10\n"
                "Approved By: Dr. Elena Vance",
            )
        ],
        classified_doc_type="certificate_of_analysis",
    )
    assert bundle.doc_identifier == "COA-2026-500"
    assert bundle.field_details["doc_identifier"].source_page == 1
    assert bundle.field_details["doc_identifier"].extraction_method == "regex_key_value"
    assert bundle.field_details["doc_identifier"].validation_status == "valid"

    # Missing fields must remain None and marked missing
    assert bundle.expiration_date is None
    assert bundle.field_details["expiration_date"].value is None
    assert bundle.field_details["expiration_date"].validation_status == "missing"
    assert bundle.field_details["expiration_date"].extraction_method == "not_found"


def test_metadata_extraction_detects_cross_page_conflicts():
    extractor = MetadataExtractionService()
    bundle = extractor.extract_for_segment(
        [
            (1, "Document ID: COA-101\nEffective Date: 2026-01-10"),
            (2, "Document ID: COA-999\nEffective Date: 2026-02-20"),
        ]
    )
    assert bundle.validation_status == "conflicting"
    assert bundle.field_details["doc_identifier"].validation_status == "conflicting"
    assert len(bundle.field_details["doc_identifier"].conflicts) == 2
    assert bundle.field_details["effective_date"].validation_status == "conflicting"


def test_compliance_engine_fires_all_deterministic_rules(db_session, test_settings: Settings):
    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    doc = Document(
        id=uuid.uuid4(),
        workspace_id=ws_id,
        filename="test.pdf",
        original_filename="test.pdf",
        content_type="application/pdf",
        file_size_bytes=100,
        sha256_hash="a" * 64,
        storage_uri="x/y/original.pdf",
        page_count=2,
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
        end_page=2,
        doc_type="vendor_certificate",
        classification_confidence=0.45,
        classification_rationale="Low confidence test",
        classification_evidence=[],
        boundary_confidence=1.0,
        boundary_evidence=[],
        needs_review=True,
    )
    db_session.add(seg)
    db_session.flush()

    meta = DocumentMetadata(
        id=uuid.uuid4(),
        document_id=doc.id,
        segment_id=seg.id,
        workspace_id=ws_id,
        doc_identifier="VC-001",
        organization=None,  # Missing required org/vendor
        effective_date=date(2021, 1, 1),  # > 3 years old
        expiration_date=date(2020, 6, 1),  # Expired AND earlier than effective_date!
        review_date=date(2022, 1, 1),  # Overdue review
        approval_info=None,  # Missing approval
        field_details={
            "doc_identifier": {"value": "VC-001", "validation_status": "conflicting", "conflicts": [{"value": "VC-001", "page": 1}, {"value": "VC-002", "page": 2}], "source_page": 1},
            "review_date": {"value": "03/04/2025", "validation_status": "ambiguous", "source_page": 1, "supporting_text": "Review Date: 03/04/2025"},
            "vendor_name": {"value": "Acme", "validation_status": "conflicting", "conflicts": [{"value": "Acme", "page": 1}, {"value": "Beta", "page": 2}], "source_page": 1},
        },
        validation_status="conflicting",
        validation_errors=[],
    )
    db_session.add(meta)
    db_session.commit()

    engine = ComplianceService(db_session, test_settings)
    findings = engine.evaluate_document(
        workspace_id=ws_id,
        document_id=doc.id,
        segments=[seg],
        metadata_by_segment={seg.id: meta},
        reference_date=date(2026, 12, 8),
    )
    rule_keys = {f.rule_key for f in findings}
    assert "MISSING_REQUIRED_METADATA" in rule_keys
    assert "INVALID_DATE_FORMAT" in rule_keys
    assert "EXPIRED_DOCUMENT" in rule_keys
    assert "OVERDUE_REVIEW" in rule_keys
    assert "MISSING_APPROVAL_INFO" in rule_keys
    assert "DATE_INCONSISTENCY" in rule_keys
    assert "INCONSISTENT_IDENTIFIERS" in rule_keys
    assert "CONFLICTING_METADATA" in rule_keys
    assert "AMBIGUOUS_SEGMENT_OR_CLASSIFICATION" in rule_keys
