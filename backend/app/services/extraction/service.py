from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import fitz
import numpy as np
import pdfplumber

from app.core.config import Settings
from app.core.logging import get_logger
from app.services.ocr.base import OCRPageResult
from app.services.ocr.factory import OCREngineManager, get_ocr_manager

logger = get_logger(__name__)


@dataclass
class ExtractedPageData:
    page_number: int
    extracted_text: str
    extraction_method: str
    quality_score: float
    ocr_used: bool
    char_count: int
    word_count: int
    bbox_data: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    error_message: str | None = None
    ocr_result: OCRPageResult | None = None


def _compute_text_metrics(text: str) -> tuple[int, int, float]:
    """Return (non_ws_chars, word_count, garbled_ratio)."""
    stripped_chars = [ch for ch in text if not ch.isspace()]
    non_ws = len(stripped_chars)
    if non_ws == 0:
        return 0, 0, 0.0

    words = [w for w in text.split() if sum(c.isalnum() for c in w) >= 2]
    garbled = sum(
        1
        for ch in stripped_chars
        if ch == "\ufffd" or (ord(ch) < 32) or (0x7F <= ord(ch) <= 0x9F)
    )
    return non_ws, len(words), garbled / non_ws


def _estimate_image_coverage(page: fitz.Page) -> float:
    """Estimate fraction of page area covered by embedded raster images."""
    page_area = abs(page.rect.get_area())
    if page_area <= 0:
        return 0.0
    total_img_area = 0.0
    try:
        for info in page.get_image_info(xrefs=True):
            bbox = info.get("bbox")
            if bbox and len(bbox) == 4:
                rect = fitz.Rect(bbox) & page.rect
                total_img_area += max(0.0, rect.get_area())
    except Exception:
        return 0.0
    return min(1.0, total_img_area / page_area)


def _render_page_bgr(page: fitz.Page, dpi: int) -> np.ndarray:
    """Render a PyMuPDF page to a BGR numpy array for OpenCV / OCR engines."""
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 3:
        # PyMuPDF outputs RGB; convert to BGR for OpenCV consistency
        return arr[:, :, ::-1].copy()
    if pix.n == 1:
        return np.repeat(arr, 3, axis=2)
    return arr[:, :, :3][:, :, ::-1].copy()


class ExtractionService:
    """Page-level PDF extraction with deterministic digital-vs-OCR routing."""

    def __init__(
        self,
        settings: Settings,
        ocr_manager: OCREngineManager | None = None,
    ) -> None:
        self.settings = settings
        self.ocr_manager = ocr_manager or get_ocr_manager()

    def extract_document(self, pdf_path: str | Path) -> list[ExtractedPageData]:
        """Extract all pages from a PDF, routing scanned/low-quality pages to OCR."""
        path = Path(pdf_path)
        pages_out: list[ExtractedPageData] = []

        fitz_doc = fitz.open(str(path))
        plumber_doc = None
        try:
            try:
                plumber_doc = pdfplumber.open(str(path))
            except Exception as exc:
                logger.warning(
                    "pdfplumber failed to open PDF; continuing with PyMuPDF",
                    extra={"extra_fields": {"path": str(path), "error": str(exc)}},
                )

            for idx in range(fitz_doc.page_count):
                page_num = idx + 1
                fitz_page = fitz_doc.load_page(idx)
                plumber_page = (
                    plumber_doc.pages[idx]
                    if plumber_doc is not None and idx < len(plumber_doc.pages)
                    else None
                )
                page_data = self._extract_single_page(fitz_page, plumber_page, page_num)
                pages_out.append(page_data)
        finally:
            if plumber_doc is not None:
                plumber_doc.close()
            fitz_doc.close()

        return pages_out

    def _extract_single_page(
        self,
        fitz_page: fitz.Page,
        plumber_page: Any | None,
        page_num: int,
    ) -> ExtractedPageData:
        warnings: list[str] = []
        raw_fitz_text = (fitz_page.get_text("text") or "").strip()
        non_ws, word_count, garbled_ratio = _compute_text_metrics(raw_fitz_text)
        image_coverage = _estimate_image_coverage(fitz_page)

        # Heuristic: page is digitally usable when embedded text meets char/word thresholds
        # and does not suffer from broken font-encoding garbled characters.
        is_digital = (
            non_ws >= self.settings.OCR_PAGE_TEXT_MIN_CHARS
            and word_count >= self.settings.OCR_PAGE_MIN_WORDS
            and garbled_ratio <= self.settings.OCR_MAX_GARBLED_RATIO
        )

        if is_digital:
            return self._extract_digital_page(
                fitz_page=fitz_page,
                plumber_page=plumber_page,
                page_num=page_num,
                raw_fitz_text=raw_fitz_text,
                non_ws=non_ws,
                word_count=word_count,
                garbled_ratio=garbled_ratio,
                image_coverage=image_coverage,
                warnings=warnings,
            )

        # Render page to evaluate blankness or run OCR
        bgr_img = _render_page_bgr(fitz_page, dpi=self.settings.OCR_RENDER_DPI)
        pixel_std = float(np.std(bgr_img))
        if non_ws == 0 and image_coverage < 0.01 and pixel_std < 2.0:
            warnings.append("blank_or_nearly_blank_page")
            return ExtractedPageData(
                page_number=page_num,
                extracted_text="",
                extraction_method="blank_page",
                quality_score=0.0,
                ocr_used=False,
                char_count=0,
                word_count=0,
                bbox_data={"words": [], "tables": []},
                warnings=warnings,
            )

        if non_ws > 0 and garbled_ratio > self.settings.OCR_MAX_GARBLED_RATIO:
            warnings.append(f"garbled_embedded_text_routed_to_ocr(ratio={garbled_ratio:.2f})")
        elif non_ws < self.settings.OCR_PAGE_TEXT_MIN_CHARS:
            warnings.append(
                f"low_embedded_text_routed_to_ocr(chars={non_ws},image_cov={image_coverage:.2f})"
            )

        return self._run_ocr_with_fallback(bgr_img, page_num, warnings)

    def _extract_digital_page(
        self,
        *,
        fitz_page: fitz.Page,
        plumber_page: Any | None,
        page_num: int,
        raw_fitz_text: str,
        non_ws: int,
        word_count: int,
        garbled_ratio: float,
        image_coverage: float,
        warnings: list[str],
    ) -> ExtractedPageData:
        tables_payload: list[list[list[str | None]]] = []
        plumber_text = ""

        if plumber_page is not None:
            try:
                plumber_text = (plumber_page.extract_text() or "").strip()
                extracted_tables = plumber_page.extract_tables() or []
                for tbl in extracted_tables:
                    if tbl:
                        tables_payload.append(tbl)
            except Exception as exc:
                warnings.append(f"pdfplumber_extraction_warning:{exc}")

        # Prefer PyMuPDF reading-order text when comparable, or combine if pdfplumber adds table clarity
        final_text = raw_fitz_text
        if len(plumber_text) > len(raw_fitz_text) * 1.15:
            final_text = plumber_text

        words_meta: list[dict[str, Any]] = []
        try:
            for w in fitz_page.get_text("words")[:500]:
                words_meta.append(
                    {
                        "x1": round(float(w[0]), 2),
                        "y1": round(float(w[1]), 2),
                        "x2": round(float(w[2]), 2),
                        "y2": round(float(w[3]), 2),
                        "text": str(w[4]),
                    }
                )
        except Exception as exc:
            warnings.append(f"word_bbox_warning:{exc}")

        if image_coverage > self.settings.OCR_IMAGE_COVERAGE_THRESHOLD:
            warnings.append(f"mixed_page_contains_embedded_images(coverage={image_coverage:.2f})")

        quality = max(0.0, min(1.0, 1.0 - garbled_ratio))
        final_non_ws, final_words, _ = _compute_text_metrics(final_text)

        return ExtractedPageData(
            page_number=page_num,
            extracted_text=final_text,
            extraction_method="digital_pymupdf_pdfplumber" if plumber_page is not None else "digital_pymupdf",
            quality_score=round(quality, 4),
            ocr_used=False,
            char_count=final_non_ws or non_ws,
            word_count=final_words or word_count,
            bbox_data={"words": words_meta, "tables": tables_payload},
            warnings=warnings,
        )

    def _run_ocr_with_fallback(
        self,
        bgr_img: np.ndarray,
        page_num: int,
        warnings: list[str],
    ) -> ExtractedPageData:
        primary_name = self.settings.OCR_PRIMARY_ENGINE
        engine = self.ocr_manager.get_engine(primary_name)
        ocr_res = engine.recognize(
            bgr_img,
            page_num,
            preprocess=self.settings.OCR_PREPROCESS_DEFAULT,
        )
        warnings.extend(ocr_res.warnings)

        fallback_name = (self.settings.OCR_FALLBACK_ENGINE or "").strip().lower()
        if (ocr_res.error or not ocr_res.text.strip()) and fallback_name and fallback_name != primary_name:
            warnings.append(f"primary_ocr_fallback_triggered:{primary_name}->{fallback_name}")
            fb_engine = self.ocr_manager.get_engine(fallback_name)
            fb_res = fb_engine.recognize(
                bgr_img,
                page_num,
                preprocess=self.settings.OCR_PREPROCESS_DEFAULT,
            )
            if not fb_res.error and fb_res.text.strip():
                ocr_res = fb_res
                warnings.extend(fb_res.warnings)

        text = ocr_res.text.strip()
        non_ws, word_count, _ = _compute_text_metrics(text)
        quality = ocr_res.confidence if ocr_res.confidence is not None else (0.5 if text else 0.0)

        return ExtractedPageData(
            page_number=page_num,
            extracted_text=text,
            extraction_method=f"ocr_{ocr_res.engine}",
            quality_score=round(float(quality), 4),
            ocr_used=True,
            char_count=non_ws,
            word_count=word_count,
            bbox_data={"ocr_bboxes": [b.model_dump() for b in ocr_res.bboxes[:500]]},
            warnings=warnings,
            error_message=ocr_res.error,
            ocr_result=ocr_res,
        )
