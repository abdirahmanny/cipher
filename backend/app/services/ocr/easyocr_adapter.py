import gc
import importlib.util
import time
from typing import Any

import numpy as np

from app.services.ocr.base import OCRBoundingBox, OCREngine, OCRPageResult
from app.services.ocr.preprocessing import preprocess_for_ocr


class EasyOCRAdapter(OCREngine):
    """PyTorch-backed comparative OCR adapter (CPU, lazy-loaded)."""

    engine_name = "easyocr"

    def __init__(self) -> None:
        self._reader: Any = None

    def is_available(self) -> bool:
        return (
            importlib.util.find_spec("easyocr") is not None
            and importlib.util.find_spec("torch") is not None
        )

    def _get_reader(self) -> Any:
        if self._reader is None:
            import easyocr

            self._reader = easyocr.Reader(["en"], gpu=False, verbose=False)
        return self._reader

    def unload(self) -> None:
        self._reader = None
        gc.collect()

    def recognize(
        self,
        image: np.ndarray,
        page_number: int,
        *,
        preprocess: bool = True,
    ) -> OCRPageResult:
        start = time.perf_counter()
        warnings: list[str] = []
        if not self.is_available():
            return OCRPageResult(
                page_number=page_number,
                engine=self.engine_name,
                duration_ms=(time.perf_counter() - start) * 1000.0,
                error="EasyOCR / PyTorch package is not installed.",
            )

        try:
            proc_img = image
            if preprocess:
                proc_img, prep_notes = preprocess_for_ocr(image)
                warnings.extend(prep_notes)

            reader = self._get_reader()
            # Cap canvas_size on CPU to prevent CRAFT memory spikes on high-DPI scans
            raw_entries = reader.readtext(
                proc_img,
                detail=1,
                paragraph=False,
                canvas_size=1600,
                mag_ratio=1.0,
            )

            items: list[tuple[float, float, str, OCRBoundingBox]] = []
            confs: list[float] = []

            for entry in raw_entries:
                if not entry or len(entry) < 3:
                    continue
                poly, text, conf = entry[0], str(entry[1]).strip(), float(entry[2])
                if not text:
                    continue
                xs = [float(pt[0]) for pt in poly]
                ys = [float(pt[1]) for pt in poly]
                x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
                norm_conf = max(0.0, min(1.0, conf))
                confs.append(norm_conf)
                items.append(
                    (
                        y1,
                        x1,
                        text,
                        OCRBoundingBox(text=text, bbox=[x1, y1, x2, y2], confidence=norm_conf),
                    )
                )

            # Group boxes roughly on the same horizontal line (12px tolerance)
            items.sort(key=lambda item: item[0])
            grouped_lines: list[list[tuple[float, float, str, OCRBoundingBox]]] = []
            for item in items:
                if not grouped_lines or abs(item[0] - grouped_lines[-1][0][0]) > 14.0:
                    grouped_lines.append([item])
                else:
                    grouped_lines[-1].append(item)

            ordered_lines: list[str] = []
            bboxes: list[OCRBoundingBox] = []
            for line in grouped_lines:
                line.sort(key=lambda item: item[1])
                ordered_lines.append(" ".join(item[2] for item in line))
                bboxes.extend(item[3] for item in line)

            full_text = "\n".join(ordered_lines).strip()
            mean_conf = (sum(confs) / len(confs)) if confs else None
            if not full_text:
                warnings.append("empty_ocr_output")

            return OCRPageResult(
                text=full_text,
                page_number=page_number,
                bboxes=bboxes,
                confidence=mean_conf,
                duration_ms=(time.perf_counter() - start) * 1000.0,
                engine=self.engine_name,
                warnings=warnings,
            )
        except Exception as exc:
            return OCRPageResult(
                page_number=page_number,
                engine=self.engine_name,
                duration_ms=(time.perf_counter() - start) * 1000.0,
                warnings=warnings,
                error=f"EasyOCR failed: {exc}",
            )
