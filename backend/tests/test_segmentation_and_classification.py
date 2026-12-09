from app.services.classification.service import ClassificationService
from app.services.segmentation.service import SegmentationService


def test_bundled_pdf_segmentation_splits_logical_documents():
    pages = [
        (
            1,
            "SUPPLIER DATA FORM\nDocument ID: SDF-001\nOrganization: Horizon Inc\n"
            "Effective Date: 2026-01-01\nFacility Address: 10 Main St\nPage 1 of 2",
        ),
        (
            2,
            "SUPPLIER DATA FORM - CONTINUATION\nDocument ID: SDF-001\nScope of Supply: Vials\nPage 2 of 2",
        ),
        (
            3,
            "CERTIFICATE OF ANALYSIS\nDocument ID: COA-002\nOrganization: Horizon Inc\n"
            "Effective Date: 2026-02-01\nAssay: 99.8%\nPage 1 of 2",
        ),
        (
            4,
            "CERTIFICATE OF ANALYSIS - APPENDIX\nDocument ID: COA-002\nHeavy Metals < 5 ppm\nPage 2 of 2",
        ),
        (
            5,
            "REGULATORY COMPLIANCE DECLARATION\nDocument ID: CMP-003\nOrganization: Horizon Inc\n"
            "Effective Date: 2026-03-01\nRoHS & REACH Compliant\nPage 1 of 1",
        ),
    ]

    segmenter = SegmentationService()
    segments = segmenter.segment_pages(pages)
    assert len(segments) == 3
    assert (segments[0].start_page, segments[0].end_page) == (1, 2)
    assert (segments[1].start_page, segments[1].end_page) == (3, 4)
    assert (segments[2].start_page, segments[2].end_page) == (5, 5)
    assert all(not s.needs_review for s in segments)


def test_ambiguous_boundary_is_flagged_for_review():
    pages = [
        (1, "CERTIFICATE OF ANALYSIS\nDocument ID: COA-100\nPage 1 of 2"),
        # Only a header keyword without page reset or doc ID change -> score 0.40 (< 0.65)
        (2, "VENDOR CERTIFICATE\nAdditional supporting notes without page reset."),
    ]
    segmenter = SegmentationService()
    segments = segmenter.segment_pages(pages)
    assert len(segments) == 2
    assert segments[1].needs_review is True
    assert any(ev["signal"] == "ambiguous_boundary_flagged_for_review" for ev in segments[1].boundary_evidence)


def test_classification_categories_and_unknown_review_flag():
    clf = ClassificationService()

    coa = clf.classify_segment([
        (1, "CERTIFICATE OF ANALYSIS\nLot Number: L-100\nAssay Purity: 99.5%\nMeets specification")
    ])
    assert coa.doc_type == "certificate_of_analysis"
    assert coa.confidence >= 0.65
    assert coa.needs_review is False

    sdf = clf.classify_segment([
        (1, "SUPPLIER DATA FORM\nSupplier Name: Aetheris\nFacility Address: 100 Park\nQuality Contact: qa@ex.com")
    ])
    assert sdf.doc_type == "supplier_data_form"

    vc = clf.classify_segment([
        (1, "VENDOR QUALIFICATION CERTIFICATE\nHereby certifies ISO 9001 and cGMP compliance")
    ])
    assert vc.doc_type == "vendor_certificate"

    cmp_res = clf.classify_segment([
        (1, "REGULATORY COMPLIANCE DECLARATION\nStatement of compliance with RoHS and REACH SVHC")
    ])
    assert cmp_res.doc_type == "compliance_form"

    bmr = clf.classify_segment([
        (1, "BATCH MANUFACTURING RECORD\nTheoretical Yield: 100kg\nActual Yield: 99kg\nLine Clearance")
    ])
    assert bmr.doc_type == "manufacturing_record"

    unk = clf.classify_segment([(1, "Miscellaneous memo regarding cafeteria hours.")])
    assert unk.doc_type == "unknown"
    assert unk.needs_review is True
