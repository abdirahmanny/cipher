import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class OCRBenchmarkRequest(BaseModel):
    engines: list[Literal["tesseract", "paddleocr", "easyocr"]] = Field(
        default_factory=lambda: ["tesseract", "paddleocr", "easyocr"]
    )
    preprocess: bool = True
    dpi: int = Field(default=200, ge=100, le=400)
    dataset_manifest_path: str | None = None


class OCREngineSummary(BaseModel):
    engine: str
    available: bool
    pages_evaluated: int
    pages_failed: int
    failure_rate: float
    mean_cer: float | None = None
    mean_wer: float | None = None
    mean_latency_ms: float | None = None
    total_latency_ms: float = 0.0
    mean_confidence: float | None = None
    layout_recovery_metric: str = "unavailable (no ground-truth layout annotations)"
    notes: str | None = None


class OCRBenchmarkItemResult(BaseModel):
    item_key: str
    page_number: int
    engine: str
    cer: float | None = None
    wer: float | None = None
    latency_ms: float
    confidence: float | None = None
    failed: bool
    error: str | None = None
    warnings: list[str] = Field(default_factory=list)
    extracted_text_preview: str = ""


class OCRBenchmarkRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID | None = None
    suite: str
    dataset_version: str
    config_snapshot: dict[str, Any]
    summary_metrics: dict[str, Any]
    status: str
    notes: str | None = None
    created_at: datetime
    items: list[OCRBenchmarkItemResult] = Field(default_factory=list)
