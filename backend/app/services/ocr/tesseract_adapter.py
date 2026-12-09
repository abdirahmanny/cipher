import shutil
import time

import numpy as np
import pytesseract
from PIL import Image

from app.services.ocr.base import OCRBoundingBox, OCREngine, OCRPageResult
from app.services.ocr.preprocessing import preprocess_for_ocr


class TesseractAdapter(OCREngine):
    """Lightweight CPU baseline OCR adapter backed by Tesseract."""

    engine_name = "tesseract"

    def is_available(self) -> bool:
        return shutil.which("tesseract") is not None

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
                error="Tesseract binary not found on PATH.",
            )

        try:
            proc_img = image
            if preprocess:
                proc_img, prep_notes = preprocess_for_ocr(image)
                warnings.extend(prep_notes)

            pil_img = Image.fromarray(proc_img)
            data = pytesseract.image_to_data(
                pil_img,
                lang="eng",
                config="--psm 6",
                output_type=pytesseract.Output.DICT,
            )

            lines: dict[tuple[int, int, int], list[str]] = {}
            bboxes: list[OCRBoundingBox] = []
            confs: list[float] = []

            n_boxes = len(data.get("text", []))
            for idx in range(n_boxes):
                raw_word = (data["text"][idx] or "").strip()
                if not raw_word:
                    continue
                try:
                    raw_conf = float(data["conf"][idx])
                except (TypeError, ValueError):
                    raw_conf = -1.0

                norm_conf = max(0.0, min(1.0, raw_conf / 100.0)) if raw_conf >= 0 else None
                if norm_conf is not None:
                    confs.append(norm_conf)

                x = float(data["left"][idx])
                y = float(data["top"][idx])
                w = float(data["width"][idx])
                h = float(data["height"][idx])
                bboxes.append(
                    OCRBoundingBox(
                        text=raw_word,
                        bbox=[x, y, x + w, y + h],
                        confidence=norm_conf,
                    )
                )

                key = (
                    int(data["block_num"][idx]),
                    int(data["par_num"][idx]),
                    int(data["line_num"][idx]),
                )
                lines.setdefault(key, []).append(raw_word)

            ordered_lines = [" ".join(words) for words in lines.values()]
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
                error=f"Tesseract OCR failed: {exc}",
            )
