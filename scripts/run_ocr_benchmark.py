"""Run reproducible sequential OCR benchmark across Tesseract, PaddleOCR, and EasyOCR."""

import json
import sys
from pathlib import Path

sys.path.insert(0, "/app")

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.services.benchmark.ocr_benchmark import OCRBenchmarkService


def main() -> None:
    settings = get_settings()
    session_factory = get_session_factory()
    db = session_factory()
    try:
        svc = OCRBenchmarkService(db, settings)
        run, items = svc.run_benchmark(
            workspace_id=None,
            engines=["tesseract", "paddleocr", "easyocr"],
            preprocess=True,
            dpi=200,
            save_report=True,
        )
        print(json.dumps({"run_id": str(run.id), "summary": run.summary_metrics}, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
