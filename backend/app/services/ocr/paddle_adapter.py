import gc
import importlib.util
import time
from typing import Any

import cv2
import numpy as np

from app.services.ocr.base import OCRBoundingBox, OCREngine, OCRPageResult
from app.services.ocr.preprocessing import preprocess_for_ocr


class PaddleOCRAdapter(OCREngine):
    """Structured OCR adapter backed by PaddleOCR (CPU, lazy-loaded)."""

    engine_name = "paddleocr"

    def __init__(self) -> None:
        self._engine: Any = None

    def is_available(self) -> bool:
        return (
            importlib.util.find_spec("paddleocr") is not None
            and importlib.util.find_spec("paddle") is not None
        )

    def _get_engine(self) -> Any:
        if self._engine is None:
            from paddleocr import PaddleOCR

            self._engine = PaddleOCR(
                use_angle_cls=True,
                lang="en",
                use_gpu=False,
                show_log=False,
            )
        return self._engine

    def unload(self) -> None:
        self._engine = None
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
                error="PaddleOCR / PaddlePaddle package is not installed.",
            )

        try:
            proc_img = image
            if preprocess:
                gray, prep_notes = preprocess_for_ocr(image)
                warnings.extend(prep_notes)
                proc_img = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
            elif proc_img.ndim == 2:
                proc_img = cv2.cvtColor(proc_img, cv2.COLOR_GRAY2BGR)

            engine = self._get_engine()
            raw_result = engine.ocr(proc_img, cls=True)

            lines: list[tuple[float, float, str, OCRBoundingBox]] = []
            confs: list[float] = []

            if raw_result and isinstance(raw_result, list):
                page_entries = raw_result[0] if raw_result[0] is not None else []
                for entry in page_entries:
                    if not entry or len(entry) < 2:
                        continue
                    poly, text_conf = entry[0], entry[1]
                    text = str(text_conf[0]).strip()
                    conf = float(text_conf[1]) if text_conf[1] is not None else None
                    if not text:
                        continue
                    xs = [float(pt[0]) for pt in poly]
                    ys = [float(pt[1]) for pt in poly]
                    x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
                    norm_conf = max(0.0, min(1.0, conf)) if conf is not None else None
                    if norm_conf is not None:
                        confs.append(norm_conf)
                    lines.append(
                        (
                            y1,
                            x1,
                            text,
                            OCRBoundingBox(text=text, bbox=[x1, y1, x2, y2], confidence=norm_conf),
                        )
                    )

            lines.sort(key=lambda item: (round(item[0] / 10.0), item[1]))
            full_text = "\n".join(item[2] for item in lines).strip()
            bboxes = [item[3] for item in lines]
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
                error=f"PaddleOCR failed: {exc}",
            )
