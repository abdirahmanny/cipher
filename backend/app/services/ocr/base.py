from abc import ABC, abstractmethod

import numpy as np
from pydantic import BaseModel, Field


class OCRBoundingBox(BaseModel):
    text: str
    bbox: list[float] = Field(description="[x1, y1, x2, y2] pixel coordinates")
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class OCRPageResult(BaseModel):
    text: str = ""
    page_number: int
    bboxes: list[OCRBoundingBox] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    duration_ms: float = 0.0
    engine: str
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


class OCREngine(ABC):
    """Standardized adapter interface for interchangeable OCR engines."""

    engine_name: str

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the engine binary/library is available."""

    @abstractmethod
    def recognize(
        self,
        image: np.ndarray,
        page_number: int,
        *,
        preprocess: bool = True,
    ) -> OCRPageResult:
        """Run OCR on a single rendered page image (RGB or BGR numpy array)."""

    def unload(self) -> None:
        """Release model weights/memory when switching engines."""
        return None
