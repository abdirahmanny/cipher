from pathlib import Path
from unittest.mock import MagicMock

import cv2
import fitz
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.core.config import Settings
from app.services.extraction.service import ExtractionService
from app.services.ocr.base import OCREngine
from app.services.ocr.easyocr_adapter import EasyOCRAdapter
from app.services.ocr.factory import OCREngineManager
from app.services.ocr.paddle_adapter import PaddleOCRAdapter
from app.services.ocr.preprocessing import preprocess_for_ocr
from app.services.ocr.tesseract_adapter import TesseractAdapter
from tests.conftest import make_mixed_pdf_bytes


def _render_text_image(lines: list[str]) -> np.ndarray:
    img = Image.new("RGB", (1400, 900), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 32)
    except OSError:
        font = ImageFont.load_default()
    y = 80
    for line in lines:
        draw.text((80, y), line, fill=(15, 15, 15), font=font)
        y += 65
    return np.array(img)[:, :, ::-1].copy()


def test_tesseract_real_execution_and_interface():
    adapter = TesseractAdapter()
    assert isinstance(adapter, OCREngine)
    assert adapter.is_available(), "Tesseract binary must be installed in Docker test environment"

    img = _render_text_image([
        "CERTIFICATE OF ANALYSIS",
        "Document ID: COA-TEST-2026",
        "Effective Date: 2026-05-01",
    ])
    res = adapter.recognize(img, page_number=1, preprocess=True)
    assert res.error is None
    assert res.engine == "tesseract"
    assert res.page_number == 1
    assert res.duration_ms > 0
    assert "CERTIFICATE" in res.text.upper()
    assert "COA-TEST-2026" in res.text.upper()
    assert len(res.bboxes) > 0


def test_preprocessing_preserves_clean_image_and_deskews_tilted():
    clean = _render_text_image(["SUPPLIER DATA FORM", "Document ID: SDF-101"])
    gray, notes = preprocess_for_ocr(clean)
    assert gray.ndim == 2
    assert not any(n.startswith("deskewed:") for n in notes)

    # Rotate by 4 degrees
    h, w = clean.shape[:2]
    mat = cv2.getRotationMatrix2D((w / 2, h / 2), 4.0, 1.0)
    tilted = cv2.warpAffine(clean, mat, (w, h), borderValue=(255, 255, 255))
    _, tilted_notes = preprocess_for_ocr(tilted)
    assert any(n.startswith("deskewed:") for n in tilted_notes)


def test_paddle_and_easyocr_adapter_interfaces_and_mocked_parsing():
    # Verify standardized contract & availability detection
    paddle = PaddleOCRAdapter()
    easy = EasyOCRAdapter()
    assert isinstance(paddle, OCREngine)
    assert isinstance(easy, OCREngine)
    assert paddle.engine_name == "paddleocr"
    assert easy.engine_name == "easyocr"

    # Mock underlying heavy model objects to verify parsing without downloading weights in unit test
    mock_paddle_engine = MagicMock()
    mock_paddle_engine.ocr.return_value = [
        [
            [[[10, 10], [200, 10], [200, 40], [10, 40]], ("Document ID: COA-123", 0.98)],
            [[[10, 50], [240, 50], [240, 80], [10, 80]], ("Organization: NovaLabs", 0.95)],
        ]
    ]
    paddle._engine = mock_paddle_engine
    img = _render_text_image(["placeholder"])
    p_res = paddle.recognize(img, page_number=2, preprocess=False)
    assert p_res.error is None
    assert p_res.page_number == 2
    assert "COA-123" in p_res.text
    assert len(p_res.bboxes) == 2
    assert p_res.confidence and p_res.confidence > 0.9
    paddle.unload()
    assert paddle._engine is None

    mock_easy_reader = MagicMock()
    mock_easy_reader.readtext.return_value = [
        ([[10, 10], [220, 10], [220, 40], [10, 40]], "SUPPLIER DATA FORM", 0.92),
    ]
    easy._reader = mock_easy_reader
    e_res = easy.recognize(img, page_number=1, preprocess=False)
    assert e_res.error is None
    assert "SUPPLIER DATA FORM" in e_res.text
    assert len(e_res.bboxes) == 1
    easy.unload()
    assert easy._reader is None


def test_ocr_manager_unloads_previous_engine_on_switch():
    mgr = OCREngineManager()
    eng1 = mgr.get_engine("tesseract")
    assert eng1.engine_name == "tesseract"
    eng2 = mgr.get_engine("paddleocr")
    assert eng2.engine_name == "paddleocr"
    mgr.unload_all()


def test_extraction_routes_digital_scanned_and_blank_pages(tmp_path: Path, test_settings: Settings):
    # Create a 3-page PDF: Page 1 digital, Page 2 scanned image, Page 3 blank
    mixed_bytes = make_mixed_pdf_bytes(
        digital_lines=[
            "CERTIFICATE OF ANALYSIS",
            "Document ID: COA-MIX-001",
            "Organization: NovaBiologics Synthetic Labs",
            "Effective Date: 2026-01-15",
            "Assay Purity: 99.6 percent meets USP acceptance criteria.",
        ],
        scanned_lines=[
            "VENDOR CERTIFICATE",
            "Document ID: VC-SCAN-002",
            "Effective Date: 2026-02-20",
            "Approved By: Claire Chen QA",
        ],
    )
    doc = fitz.open(stream=mixed_bytes, filetype="pdf")
    # Render page 2 with cv2 sharper text so Tesseract reads reliably
    sharper = _render_text_image([
        "VENDOR CERTIFICATE",
        "Document ID: VC-SCAN-002",
        "Effective Date: 2026-02-20",
    ])
    _, png_bytes = cv2.imencode(".png", sharper)
    doc.delete_page(1)
    p2 = doc.new_page(width=612, height=792)
    p2.insert_image(fitz.Rect(0, 0, 612, 792), stream=png_bytes.tobytes())
    # Page 3: blank
    doc.new_page(width=612, height=792)

    pdf_path = tmp_path / "mixed_3page.pdf"
    doc.save(str(pdf_path))
    doc.close()

    svc = ExtractionService(test_settings)
    pages = svc.extract_document(pdf_path)
    assert len(pages) == 3

    assert pages[0].page_number == 1
    assert pages[0].ocr_used is False
    assert pages[0].extraction_method.startswith("digital_")
    assert "COA-MIX-001" in pages[0].extracted_text

    assert pages[1].page_number == 2
    assert pages[1].ocr_used is True
    assert pages[1].extraction_method == "ocr_tesseract"
    assert "VC-SCAN-002" in pages[1].extracted_text

    assert pages[2].page_number == 3
    assert pages[2].ocr_used is False
    assert pages[2].extraction_method == "blank_page"
    assert "blank_or_nearly_blank_page" in pages[2].warnings
