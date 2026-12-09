from app.services.ocr.base import OCRBoundingBox, OCREngine, OCRPageResult
from app.services.ocr.easyocr_adapter import EasyOCRAdapter
from app.services.ocr.factory import OCREngineManager, get_ocr_manager
from app.services.ocr.paddle_adapter import PaddleOCRAdapter
from app.services.ocr.preprocessing import preprocess_for_ocr
from app.services.ocr.tesseract_adapter import TesseractAdapter

__all__ = [
    "OCRBoundingBox",
    "OCREngine",
    "OCRPageResult",
    "OCREngineManager",
    "get_ocr_manager",
    "TesseractAdapter",
    "PaddleOCRAdapter",
    "EasyOCRAdapter",
    "preprocess_for_ocr",
]
