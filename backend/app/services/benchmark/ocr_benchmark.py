import gc
import json
import multiprocessing
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import fitz
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models.evaluation import EvaluationResult, EvaluationRun
from app.models.ocr import OCRResult
from app.schemas.benchmark import OCRBenchmarkItemResult, OCREngineSummary
from app.services.benchmark.metrics import compute_cer, compute_wer
from app.services.ocr.factory import OCREngineManager, get_ocr_manager

logger = get_logger(__name__)


def _run_engine_in_subprocess(
    engine_name: str,
    rendered_items_payload: list[dict[str, Any]],
    preprocess: bool,
    dpi: int,
    has_layout_gt: bool,
) -> dict[str, Any]:
    """Execute one OCR engine sequentially in a spawned subprocess so OS reclaims C++/PyTorch RAM."""
    mgr = OCREngineManager()
    adapter = mgr.create_adapter(engine_name)
    if not adapter.is_available():
        return {
            "available": False,
            "summary": OCREngineSummary(
                engine=engine_name,
                available=False,
                pages_evaluated=0,
                pages_failed=len(rendered_items_payload),
                failure_rate=1.0,
                layout_recovery_metric=(
                    "measured" if has_layout_gt else "unavailable (no ground-truth layout annotations)"
                ),
                notes=f"Engine '{engine_name}' is not installed/available in this runtime.",
            ).model_dump(),
            "items": [],
        }

    engine = mgr.get_engine(engine_name)
    results: list[dict[str, Any]] = []
    cers: list[float] = []
    wers: list[float] = []
    latencies: list[float] = []
    confs: list[float] = []
    failed_count = 0

    try:
        for item in rendered_items_payload:
            pdf_full = Path(item["pdf_full"])
            page_num = int(item["page_number"])
            gt_text = str(item["ground_truth_text"])
            item_key = str(item["item_key"])

            img = _render_pdf_page_bgr(pdf_full, page_num, dpi=dpi)
            res = engine.recognize(img, page_num, preprocess=preprocess)
            failed = bool(res.error) or (bool(gt_text.strip()) and not res.text.strip())
            if failed:
                failed_count += 1

            cer = compute_cer(gt_text, res.text) if not res.error else None
            wer = compute_wer(gt_text, res.text) if not res.error else None
            if cer is not None:
                cers.append(cer)
            if wer is not None:
                wers.append(wer)
            latencies.append(res.duration_ms)
            if res.confidence is not None:
                confs.append(res.confidence)

            results.append(
                {
                    "item_key": item_key,
                    "page_number": page_num,
                    "raw_text": res.text,
                    "confidence": res.confidence,
                    "latency_ms": round(res.duration_ms, 2),
                    "bboxes": [b.model_dump() for b in res.bboxes[:300]],
                    "warnings": res.warnings,
                    "error": res.error,
                    "cer": cer,
                    "wer": wer,
                    "failed": failed,
                }
            )
    finally:
        mgr.unload_all()
        gc.collect()

    total_pages = len(rendered_items_payload)
    summary = OCREngineSummary(
        engine=engine_name,
        available=True,
        pages_evaluated=total_pages,
        pages_failed=failed_count,
        failure_rate=round(failed_count / total_pages, 4),
        mean_cer=round(sum(cers) / len(cers), 4) if cers else None,
        mean_wer=round(sum(wers) / len(wers), 4) if wers else None,
        mean_latency_ms=round(sum(latencies) / len(latencies), 2) if latencies else None,
        total_latency_ms=round(sum(latencies), 2),
        mean_confidence=round(sum(confs) / len(confs), 4) if confs else None,
        layout_recovery_metric=(
            "measured" if has_layout_gt else "unavailable (no ground-truth layout annotations)"
        ),
    ).model_dump()
    return {"available": True, "summary": summary, "items": results}


def _render_pdf_page_bgr(pdf_path: Path, page_number: int, dpi: int) -> np.ndarray:
    doc = fitz.open(str(pdf_path))
    try:
        page = doc.load_page(page_number - 1)
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        if pix.n == 3:
            return arr[:, :, ::-1].copy()
        if pix.n == 1:
            return np.repeat(arr, 3, axis=2)
        return arr[:, :, :3][:, :, ::-1].copy()
    finally:
        doc.close()


class OCRBenchmarkService:
    """Sequential reproducible OCR benchmark comparing Tesseract, PaddleOCR, and EasyOCR."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        ocr_manager: OCREngineManager | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.ocr_manager = ocr_manager or get_ocr_manager()

    def _resolve_manifest(self, manifest_path: str | None) -> Path:
        if manifest_path:
            p = Path(manifest_path)
            if not p.is_absolute():
                p = Path(self.settings.SAMPLE_DOCUMENTS_DIR) / manifest_path
        else:
            p = Path(self.settings.SAMPLE_DOCUMENTS_DIR) / "ocr_ground_truth" / "manifest.json"
        p = p.resolve()
        if not p.is_file():
            raise NotFoundError(f"OCR ground-truth manifest not found at '{p}'.")
        return p

    def run_benchmark(
        self,
        *,
        workspace_id: uuid.UUID | None,
        engines: list[str],
        preprocess: bool = True,
        dpi: int = 200,
        dataset_manifest_path: str | None = None,
        save_report: bool = True,
    ) -> tuple[EvaluationRun, list[OCRBenchmarkItemResult]]:
        manifest_path = self._resolve_manifest(dataset_manifest_path)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        items = manifest.get("items", [])
        if not items:
            raise ValidationError("OCR ground-truth manifest contains no benchmark items.")

        dataset_version = manifest.get("dataset_version", "synthetic-v1")
        has_layout_gt = bool(manifest.get("has_layout_ground_truth", False))

        base_dir = manifest_path.parent
        payload_items: list[dict[str, Any]] = []
        for item in items:
            pdf_rel = item["pdf_path"]
            pdf_full = (base_dir / pdf_rel).resolve()
            if not pdf_full.is_file():
                raise NotFoundError(f"Benchmark PDF '{pdf_full}' referenced in manifest not found.")
            payload_items.append(
                {
                    "item_key": str(item["item_key"]),
                    "pdf_full": str(pdf_full),
                    "page_number": int(item.get("page_number", 1)),
                    "ground_truth_text": str(item["ground_truth_text"]),
                }
            )

        use_subprocess_isolation = len(engines) > 1
        run = EvaluationRun(
            workspace_id=workspace_id,
            suite="ocr",
            dataset_version=dataset_version,
            config_snapshot={
                "engines": engines,
                "preprocess": preprocess,
                "dpi": dpi,
                "manifest": str(manifest_path.name),
                "sequential_execution": True,
                "subprocess_isolation": use_subprocess_isolation,
            },
            summary_metrics={},
            status="RUNNING",
        )
        self.db.add(run)
        self.db.flush()

        all_item_results: list[OCRBenchmarkItemResult] = []
        engine_summaries: dict[str, dict[str, Any]] = {}

        # Run engines sequentially; when multiple engines are requested, isolate each in a
        # spawned subprocess so PaddlePaddle/PyTorch C++ heaps are fully reclaimed between engines.
        for engine_name in engines:
            if use_subprocess_isolation:
                ctx = multiprocessing.get_context("spawn")
                with ctx.Pool(processes=1) as pool:
                    outcome = pool.apply(
                        _run_engine_in_subprocess,
                        (engine_name, payload_items, preprocess, dpi, has_layout_gt),
                    )
            else:
                outcome = _run_engine_in_subprocess(
                    engine_name, payload_items, preprocess, dpi, has_layout_gt
                )

            engine_summaries[engine_name] = outcome["summary"]
            if not outcome["available"]:
                continue

            for rec in outcome["items"]:
                self.db.add(
                    OCRResult(
                        workspace_id=workspace_id,
                        evaluation_run_id=run.id,
                        page_number=rec["page_number"],
                        engine_name=engine_name,
                        raw_text=rec["raw_text"],
                        confidence=rec["confidence"],
                        latency_ms=rec["latency_ms"],
                        bbox_data=rec["bboxes"],
                        warnings=rec["warnings"],
                        error_message=rec["error"],
                        cer=rec["cer"],
                        wer=rec["wer"],
                    )
                )
                for metric_name, metric_val in (
                    ("cer", rec["cer"]),
                    ("wer", rec["wer"]),
                    ("latency_ms", rec["latency_ms"]),
                ):
                    self.db.add(
                        EvaluationResult(
                            run_id=run.id,
                            item_key=rec["item_key"],
                            variant=engine_name,
                            metric_name=metric_name,
                            metric_value=metric_val,
                            details={"page_number": rec["page_number"], "failed": rec["failed"]},
                        )
                    )

                all_item_results.append(
                    OCRBenchmarkItemResult(
                        item_key=rec["item_key"],
                        page_number=rec["page_number"],
                        engine=engine_name,
                        cer=rec["cer"],
                        wer=rec["wer"],
                        latency_ms=rec["latency_ms"],
                        confidence=(
                            round(rec["confidence"], 4) if rec["confidence"] is not None else None
                        ),
                        failed=rec["failed"],
                        error=rec["error"],
                        warnings=rec["warnings"],
                        extracted_text_preview=rec["raw_text"][:240],
                    )
                )

        run.summary_metrics = {
            "engines": engine_summaries,
            "total_items": len(payload_items),
            "layout_recovery_available": has_layout_gt,
        }
        run.status = "COMPLETED"
        self.db.commit()
        self.db.refresh(run)

        if save_report:
            self._write_report_files(run, engine_summaries, all_item_results)

        return run, all_item_results

    def _write_report_files(
        self,
        run: EvaluationRun,
        engine_summaries: dict[str, dict[str, Any]],
        items: list[OCRBenchmarkItemResult],
    ) -> None:
        reports_dir = Path(self.settings.EVALUATION_REPORTS_DIR)
        reports_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        json_path = reports_dir / f"ocr_benchmark_{stamp}.json"
        md_path = reports_dir / f"ocr_benchmark_{stamp}.md"

        payload = {
            "run_id": str(run.id),
            "created_at": run.created_at.isoformat(),
            "dataset_version": run.dataset_version,
            "config": run.config_snapshot,
            "summary": engine_summaries,
            "items": [it.model_dump() for it in items],
        }
        json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        lines = [
            "# Cipher OCR Benchmark Report",
            "",
            f"- **Run ID**: `{run.id}`",
            f"- **Dataset Version**: `{run.dataset_version}`",
            f"- **Config**: `{json.dumps(run.config_snapshot)}`",
            "",
            "| Engine | Available | Pages | Failed | Failure Rate | Mean CER | Mean WER | Mean Latency (ms) | Layout Recovery |",
            "|---|---|---:|---:|---:|---:|---:|---:|---|",
        ]
        for eng, s in engine_summaries.items():
            lines.append(
                f"| {eng} | {s['available']} | {s['pages_evaluated']} | {s['pages_failed']} | "
                f"{s['failure_rate']} | {s.get('mean_cer')} | {s.get('mean_wer')} | "
                f"{s.get('mean_latency_ms')} | {s.get('layout_recovery_metric')} |"
            )
        md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        logger.info("Wrote OCR benchmark report", extra={"extra_fields": {"md": str(md_path)}})
