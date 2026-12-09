from threading import Lock

from app.core.exceptions import ValidationError
from app.services.ocr.base import OCREngine
from app.services.ocr.easyocr_adapter import EasyOCRAdapter
from app.services.ocr.paddle_adapter import PaddleOCRAdapter
from app.services.ocr.tesseract_adapter import TesseractAdapter


class OCREngineManager:
    """Manages OCR adapters while enforcing single-engine residency in RAM."""

    _REGISTRY: dict[str, type[OCREngine]] = {
        "tesseract": TesseractAdapter,
        "paddleocr": PaddleOCRAdapter,
        "easyocr": EasyOCRAdapter,
    }

    def __init__(self) -> None:
        self._lock = Lock()
        self._active_name: str | None = None
        self._active_engine: OCREngine | None = None

    @classmethod
    def supported_engines(cls) -> list[str]:
        return list(cls._REGISTRY.keys())

    def create_adapter(self, engine_name: str) -> OCREngine:
        key = engine_name.strip().lower()
        cls = self._REGISTRY.get(key)
        if cls is None:
            raise ValidationError(
                f"Unsupported OCR engine '{engine_name}'. Supported: {self.supported_engines()}"
            )
        return cls()

    def get_engine(self, engine_name: str) -> OCREngine:
        """Return active engine instance, unloading any previously loaded heavy engine."""
        key = engine_name.strip().lower()
        with self._lock:
            if self._active_engine is not None and self._active_name == key:
                return self._active_engine
            if self._active_engine is not None:
                self._active_engine.unload()
                self._active_engine = None
                self._active_name = None
            engine = self.create_adapter(key)
            self._active_engine = engine
            self._active_name = key
            return engine

    def unload_all(self) -> None:
        with self._lock:
            if self._active_engine is not None:
                self._active_engine.unload()
                self._active_engine = None
                self._active_name = None


_default_manager = OCREngineManager()


def get_ocr_manager() -> OCREngineManager:
    return _default_manager
