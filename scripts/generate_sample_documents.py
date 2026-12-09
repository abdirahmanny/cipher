"""Generate synthetic pharmaceutical/regulatory sample PDFs for Cipher Phase 1.

Uses only fictional organizations and synthetic identifiers.
Creates:
- Digitally generated PDFs
- Image-only scanned PDFs (clean and lightly rotated/noisy)
- Mixed digital + scanned PDF
- Bundled multi-document PDF
- Missing metadata PDF
- Conflicting metadata PDF
- Expired / overdue review PDF
- OCR ground-truth dataset + manifest.json
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas


def _write_digital_pdf(path: Path, pages: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter
    for page_lines in pages:
        y = height - 56
        for idx, line in enumerate(page_lines):
            if idx == 0:
                c.setFont("Helvetica-Bold", 14)
            elif line.startswith("---") or line.startswith("==="):
                c.setFont("Helvetica", 10)
            else:
                c.setFont("Helvetica", 10.5)
            c.drawString(54, y, line)
            y -= 18
            if y < 54:
                break
        c.showPage()
    c.save()


def _render_lines_to_image(
    lines: list[str],
    *,
    width: int = 1650,
    height: int = 2200,
    rotate_deg: float = 0.0,
) -> Image.Image:
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        title_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)
        body_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 26)
    except OSError:
        title_font = ImageFont.load_default()
        body_font = ImageFont.load_default()

    y = 100
    for idx, line in enumerate(lines):
        font = title_font if idx == 0 else body_font
        draw.text((100, y), line, fill=(15, 15, 15), font=font)
        y += 46 if idx == 0 else 38

    if rotate_deg != 0.0:
        img = img.rotate(rotate_deg, expand=False, fillcolor=(255, 255, 255))
    return img


def _write_scanned_pdf_from_pages(
    path: Path,
    pages_lines: list[list[str]],
    *,
    rotations: list[float] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    for i, lines in enumerate(pages_lines):
        rot = rotations[i] if rotations and i < len(rotations) else 0.0
        img = _render_lines_to_image(lines, rotate_deg=rot)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        page = doc.new_page(width=612, height=792)
        page.insert_image(fitz.Rect(0, 0, 612, 792), stream=buf.getvalue())
    doc.save(str(path))
    doc.close()


def _write_mixed_pdf(path: Path, digital_lines: list[str], scanned_lines: list[str]) -> None:
    tmp_digital = path.with_suffix(".digital.tmp.pdf")
    tmp_scanned = path.with_suffix(".scanned.tmp.pdf")
    _write_digital_pdf(tmp_digital, [digital_lines])
    _write_scanned_pdf_from_pages(tmp_scanned, [scanned_lines])

    merged = fitz.open()
    d1 = fitz.open(str(tmp_digital))
    d2 = fitz.open(str(tmp_scanned))
    merged.insert_pdf(d1)
    merged.insert_pdf(d2)
    merged.save(str(path))
    d1.close()
    d2.close()
    merged.close()
    tmp_digital.unlink(missing_ok=True)
    tmp_scanned.unlink(missing_ok=True)


def generate_all(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Digital Certificate of Analysis (valid, non-expired)
    _write_digital_pdf(
        output_dir / "01_digital_coa_novabiologics.pdf",
        [
            [
                "CERTIFICATE OF ANALYSIS",
                "Document ID: COA-NVB-2026-014",
                "Organization: NovaBiologics Synthetic Labs",
                "Manufacturer: NovaBiologics Site B - Boston",
                "Revision: 2.1",
                "Effective Date: 2026-03-01",
                "Expiration Date: 2028-03-01",
                "Review Date: 2027-03-01",
                "Approved By: Dr. Elena Vance, QA Director",
                "------------------------------------------------------------",
                "Material Name: Synthetic Excipient Grade A",
                "Lot Number: LOT-2026-8841",
                "Analytical Results:",
                "  - Assay Purity (HPLC): 99.7% (Specification: >= 99.0%) - PASS",
                "  - Moisture Content (KF): 0.18% (Specification: <= 0.50%) - PASS",
                "  - Heavy Metals: < 5 ppm - PASS",
                "Conclusion: Batch meets all USP release testing specifications.",
                "Page 1 of 1",
            ]
        ],
    )

    # 2. Digital Supplier Data Form (valid)
    _write_digital_pdf(
        output_dir / "02_digital_supplier_data_form.pdf",
        [
            [
                "SUPPLIER DATA FORM",
                "Document ID: SDF-AET-2025-009",
                "Organization: Aetheris Pharma Supply Corp",
                "Vendor Name: Aetheris Pharma Supply Corp",
                "Revision: 1.0",
                "Effective Date: 2025-11-15",
                "Expiration Date: 2027-11-15",
                "Approved By: Marcus Sterling, Supplier Quality Lead",
                "------------------------------------------------------------",
                "Facility Address: 420 Meridian Park, Raleigh, NC",
                "Quality Contact: quality@aetheris-synthetic.example",
                "Scope of Supply: Sterile Glass Vials and Elastomeric Stoppers",
                "Quality Management System: ISO 9001:2015 Certified",
                "Page 1 of 1",
            ]
        ],
    )

    # 3. Scanned Vendor Certificate (image-only PDF -> triggers OCR)
    _write_scanned_pdf_from_pages(
        output_dir / "03_scanned_vendor_certificate.pdf",
        [
            [
                "VENDOR QUALIFICATION CERTIFICATE",
                "Document ID: VQC-MER-2026-003",
                "Organization: Meridian BioPackaging Ltd",
                "Vendor Name: Meridian BioPackaging Ltd",
                "Effective Date: 2026-01-20",
                "Expiration Date: 2028-01-20",
                "Approved By: Claire Chen, Senior Quality Auditor",
                "Hereby certifies that Meridian BioPackaging Ltd is a",
                "certified supplier under Good Manufacturing Practice (cGMP)",
                "and ISO 15378 standards for primary packaging components.",
                "Page 1 of 1",
            ]
        ],
    )

    # 4. Mixed Digital + Scanned Manufacturing Record
    _write_mixed_pdf(
        output_dir / "04_mixed_digital_and_scanned_manufacturing.pdf",
        digital_lines=[
            "BATCH MANUFACTURING RECORD",
            "Document ID: BMR-VNG-2026-402",
            "Organization: Vanguard Excipient Works",
            "Manufacturer: Vanguard Excipient Works - Plant 3",
            "Revision: 4.0",
            "Effective Date: 2026-02-10",
            "Expiration Date: 2028-02-10",
            "Approved By: Rajesh Patel, Manufacturing QA",
            "Step 10: Dispensing and Blending Completed.",
            "Page 1 of 2",
        ],
        scanned_lines=[
            "BATCH MANUFACTURING RECORD - CONTINUATION",
            "Document ID: BMR-VNG-2026-402",
            "In-Process Control & Theoretical Yield Reconciliation",
            "Theoretical Yield: 500.0 kg | Actual Yield: 496.2 kg (99.2%)",
            "Equipment ID: BLEND-04 | Line Clearance Verified By: Operator 17",
            "Page 2 of 2",
        ],
    )

    # 5. Bundled Multi-Document Packet (3 distinct documents in 1 PDF: 2 + 2 + 1 = 5 pages)
    _write_digital_pdf(
        output_dir / "05_bundled_regulatory_packet.pdf",
        [
            # Segment 1: Supplier Data Form (Pages 1-2)
            [
                "SUPPLIER DATA FORM",
                "Document ID: SDF-BND-2026-01",
                "Organization: Horizon Synthetic Materials Inc",
                "Vendor Name: Horizon Synthetic Materials Inc",
                "Revision: 1.2",
                "Effective Date: 2026-01-05",
                "Expiration Date: 2028-01-05",
                "Approved By: Hannah Brooks, Supplier Quality",
                "Facility Address: 100 Innovation Way, Newark, DE",
                "Primary Contact: compliance@horizon-synthetic.example",
                "Page 1 of 2",
            ],
            [
                "SUPPLIER DATA FORM - QUALITY QUESTIONNAIRE",
                "Document ID: SDF-BND-2026-01",
                "Scope of Supply: Pharmaceutical Buffer Salts",
                "Quality Management System Audit Score: 96/100",
                "Page 2 of 2",
            ],
            # Segment 2: Certificate of Analysis (Pages 3-4)
            [
                "CERTIFICATE OF ANALYSIS",
                "Document ID: COA-BND-2026-02",
                "Organization: Horizon Synthetic Materials Inc",
                "Manufacturer: Horizon Plant West",
                "Revision: 1.0",
                "Effective Date: 2026-04-12",
                "Expiration Date: 2027-04-12",
                "Approved By: Dr. Samuel Ortiz, QC Lab Manager",
                "Lot Number: HSM-8812 | Assay Purity: 99.9%",
                "Page 1 of 2",
            ],
            [
                "CERTIFICATE OF ANALYSIS - ANALYTICAL APPENDIX",
                "Document ID: COA-BND-2026-02",
                "Residual Solvents (USP <467>): Conforms",
                "Microbial Enumeration: < 10 CFU/g (Meets Specification)",
                "Page 2 of 2",
            ],
            # Segment 3: Compliance Form (Page 5)
            [
                "REGULATORY COMPLIANCE DECLARATION",
                "Document ID: CMP-BND-2026-03",
                "Organization: Horizon Synthetic Materials Inc",
                "Effective Date: 2026-04-15",
                "Expiration Date: 2028-04-15",
                "Approved By: Regulatory Affairs Team",
                "Statement of Compliance: Materials comply with REACH SVHC,",
                "RoHS Directive, and BSE/TSE animal-origin-free requirements.",
                "Page 1 of 1",
            ],
        ],
    )

    # 6. Missing Metadata Compliance Form
    _write_digital_pdf(
        output_dir / "06_missing_metadata_compliance_form.pdf",
        [
            [
                "REGULATORY COMPLIANCE FORM",
                "Organization: Solis BioChemicals LLC",
                "Statement of Compliance: Product is manufactured without",
                "intentionally added heavy metals or restricted phthalates.",
                "REACH SVHC declaration attached for review.",
                "Note: Identifier, effective date, and approval signature omitted.",
                "Page 1 of 1",
            ]
        ],
    )

    # 7. Conflicting Metadata COA (conflicting doc ID and effective date across pages)
    _write_digital_pdf(
        output_dir / "07_conflicting_metadata_coa.pdf",
        [
            [
                "CERTIFICATE OF ANALYSIS",
                "Document ID: COA-CONF-2026-101",
                "Organization: Veritas Analytical Services",
                "Manufacturer: Veritas Site Alpha",
                "Effective Date: 2026-01-10",
                "Expiration Date: 2028-01-10",
                "Approved By: Linda Gomez, QA Reviewer",
                "Lot Number: VRT-1001 | Assay: 99.4% - PASS",
                "Page 1 of 2",
            ],
            [
                "CERTIFICATE OF ANALYSIS - CONTINUATION",
                "Document ID: COA-CONF-2026-999",
                "Effective Date: 2026-03-22",
                "Additional Release Testing: Endotoxin < 0.25 EU/mL",
                "Page 2 of 2",
            ],
        ],
    )

    # 8. Expired & Overdue Vendor Certificate
    _write_digital_pdf(
        output_dir / "08_expired_vendor_certificate.pdf",
        [
            [
                "VENDOR CERTIFICATE",
                "Document ID: VC-EXP-2020-044",
                "Organization: Legacy Excipient Partners",
                "Vendor Name: Legacy Excipient Partners",
                "Revision: 1.0",
                "Effective Date: 2020-01-15",
                "Expiration Date: 2023-06-30",
                "Review Date: 2022-01-15",
                "Approved By: Thomas Wright, QA Lead",
                "Hereby certifies ISO 9001 and cGMP compliance for excipient distribution.",
                "Page 1 of 1",
            ]
        ],
    )

    # 9. OCR Ground-Truth Benchmark Dataset (3 synthetic scanned pages)
    gt_dir = output_dir / "ocr_ground_truth"
    gt_dir.mkdir(parents=True, exist_ok=True)

    gt_specs = [
        {
            "item_key": "gt_coa_clean_scan",
            "pdf_path": "gt_01_coa_clean.pdf",
            "page_number": 1,
            "rotate": 0.0,
            "lines": [
                "CERTIFICATE OF ANALYSIS",
                "Document ID: COA-GT-2026-001",
                "Organization: NovaBiologics Synthetic Labs",
                "Effective Date: 2026-05-01",
                "Expiration Date: 2028-05-01",
                "Assay Purity: 99.8 percent PASS",
                "Approved By: Dr. Elena Vance",
            ],
        },
        {
            "item_key": "gt_sdf_skewed_scan",
            "pdf_path": "gt_02_sdf_skewed.pdf",
            "page_number": 1,
            "rotate": 1.8,
            "lines": [
                "SUPPLIER DATA FORM",
                "Document ID: SDF-GT-2026-002",
                "Organization: Aetheris Pharma Supply Corp",
                "Effective Date: 2026-02-14",
                "Scope of Supply: Sterile Borosilicate Glass Vials",
                "Approved By: Marcus Sterling",
            ],
        },
        {
            "item_key": "gt_compliance_clean_scan",
            "pdf_path": "gt_03_compliance_clean.pdf",
            "page_number": 1,
            "rotate": 0.0,
            "lines": [
                "REGULATORY COMPLIANCE DECLARATION",
                "Document ID: CMP-GT-2026-003",
                "Organization: Meridian BioPackaging Ltd",
                "Effective Date: 2026-04-01",
                "Expiration Date: 2029-04-01",
                "Statement: Conforms to REACH and RoHS standards.",
            ],
        },
    ]

    manifest_items = []
    for spec in gt_specs:
        pdf_out = gt_dir / spec["pdf_path"]
        _write_scanned_pdf_from_pages(
            pdf_out,
            [spec["lines"]],
            rotations=[spec["rotate"]],
        )
        manifest_items.append(
            {
                "item_key": spec["item_key"],
                "pdf_path": spec["pdf_path"],
                "page_number": spec["page_number"],
                "ground_truth_text": "\n".join(spec["lines"]),
            }
        )

    manifest = {
        "dataset_version": "synthetic-ocr-gt-v1",
        "has_layout_ground_truth": False,
        "notes": "Synthetic scanned regulatory documents with exact rendered ground-truth text.",
        "items": manifest_items,
    }
    (gt_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parent.parent
    generate_all(repo_root / "sample_documents")
    print(f"Generated synthetic sample documents in {repo_root / 'sample_documents'}")
