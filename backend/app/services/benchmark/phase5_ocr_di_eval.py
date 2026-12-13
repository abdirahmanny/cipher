"""Phase 5 Expanded OCR & Document Intelligence Evaluation Service."""

from __future__ import annotations

import json
import multiprocessing
import statistics
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import fitz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.core.metrics import read_process_memory_mb
from app.models.document import Document, DocumentMetadata, DocumentSegment
from app.models.evaluation import EvaluationResult, EvaluationRun
from app.services.benchmark.metrics import compute_cer, compute_wer
from app.services.benchmark.ocr_benchmark import _render_pdf_page_bgr
from app.services.ocr.factory import OCREngineManager


def _ocr_worker(engine_name: str, items_payload: list[dict[str, Any]], dpi: int) -> dict[str, Any]:
    mgr = OCREngineManager()
    adapter = mgr.create_adapter(engine_name)
    if not adapter.is_available():
        return {
            "engine": engine_name,
            "available": False,
            "pages_evaluated": 0,
            "failure_rate": 1.0,
            "mean_cer": None,
            "mean_wer": None,
            "mean_latency_ms": None,
            "peak_rss_mb": None,
            "items": [],
        }

    engine = mgr.get_engine(engine_name)
    cers: list[float] = []
    wers: list[float] = []
    latencies: list[float] = []
    failures = 0
    rows: list[dict[str, Any]] = []

    try:
        for item in items_payload:
            img = _render_pdf_page_bgr(Path(item["pdf_path"]), 1, dpi=dpi)
            res = engine.recognize(img, 1, preprocess=True)
            gt = item["ground_truth_text"]
            failed = bool(res.error) or not res.text.strip()
            if failed:
                failures += 1
            cer = compute_cer(gt, res.text) if not res.error else None
            wer = compute_wer(gt, res.text) if not res.error else None
            if cer is not None:
                cers.append(cer)
            if wer is not None:
                wers.append(wer)
            latencies.append(round(res.duration_ms, 2))
            rows.append({
                "filename": item["filename"],
                "scenario": item["scenario"],
                "cer": cer,
                "wer": wer,
                "latency_ms": round(res.duration_ms, 2),
                "error": res.error,
            })
        mem = read_process_memory_mb()
        return {
            "engine": engine_name,
            "available": True,
            "pages_evaluated": len(items_payload),
            "pages_failed": failures,
            "failure_rate": round(failures / max(1, len(items_payload)), 4),
            "mean_cer": round(statistics.mean(cers), 4) if cers else None,
            "mean_wer": round(statistics.mean(wers), 4) if wers else None,
            "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else None,
            "peak_rss_mb": mem.get("peak_rss_mb"),
            "items": rows,
        }
    finally:
        engine.unload()


class Phase5OCRAndDIEvalService:
    """Evaluates Tesseract, PaddleOCR, EasyOCR, native PyMuPDF, classification, and metadata extraction."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def run_evaluation(
        self,
        *,
        workspace_id: uuid.UUID,
        corpus_dir: Path | None = None,
        dataset_path: Path | None = None,
        engines: list[str] | None = None,
        persist_run: bool = True,
    ) -> dict[str, Any]:
        c_dir = corpus_dir or Path("/app/evaluation/phase5_corpus")
        ds_path = dataset_path or (
            Path(self.settings.EVALUATION_DATASETS_DIR) / "phase5_ocr_di_eval.json"
        )
        if not ds_path.is_file():
            raise NotFoundError(f"OCR/DI evaluation dataset not found at '{ds_path}'.")

        raw_ds = json.loads(ds_path.read_text(encoding="utf-8"))
        items = raw_ds.get("items", [])

        # 1. Sequential OCR evaluation on scanned/mixed subset + native PyMuPDF baseline on clean/mixed
        ocr_items = [
            {
                "filename": it["filename"],
                "scenario": it["scenario"],
                "pdf_path": str(c_dir / it["filename"]),
                "ground_truth_text": it["ground_truth_page1_text"],
            }
            for it in items
            if it["scenario"].startswith("ocr_") and (c_dir / it["filename"]).is_file()
        ]

        engine_list = engines or ["tesseract", "paddleocr", "easyocr"]
        ocr_results: dict[str, Any] = {}
        ctx = multiprocessing.get_context("spawn")
        for eng in engine_list:
            with ctx.Pool(processes=1) as pool:
                ocr_results[eng] = pool.apply(
                    _ocr_worker,
                    (eng, ocr_items, self.settings.OCR_RENDER_DPI),
                )

        # Native PyMuPDF text check over digital docs in items
        native_cers: list[float] = []
        native_wers: list[float] = []
        for it in items:
            if not it["scenario"].startswith("ocr_"):
                pdf_p = c_dir / it["filename"]
                if pdf_p.is_file():
                    with fitz.open(pdf_p) as doc:
                        txt = doc[0].get_text() if len(doc) > 0 else ""
                    native_cers.append(compute_cer(it["ground_truth_page1_text"], txt))
                    native_wers.append(compute_wer(it["ground_truth_page1_text"], txt))
        ocr_results["native_pymupdf_digital"] = {
            "engine": "native_pymupdf_digital",
            "available": True,
            "pages_evaluated": len(native_cers),
            "failure_rate": 0.0,
            "mean_cer": round(statistics.mean(native_cers), 4) if native_cers else None,
            "mean_wer": round(statistics.mean(native_wers), 4) if native_wers else None,
            "mean_latency_ms": None,
            "peak_rss_mb": None,
        }

        # 2. Classification & Metadata extraction accuracy against workspace persisted records
        docs = list(
            self.db.scalars(select(Document).where(Document.workspace_id == workspace_id)).all()
        )
        doc_by_name = {d.original_filename: d for d in docs}
        segs = list(
            self.db.scalars(
                select(DocumentSegment).where(DocumentSegment.workspace_id == workspace_id)
            ).all()
        )
        metas = list(
            self.db.scalars(
                select(DocumentMetadata).where(DocumentMetadata.workspace_id == workspace_id)
            ).all()
        )
        seg_by_doc: dict[uuid.UUID, DocumentSegment] = {}
        for s in segs:
            if s.document_id not in seg_by_doc:
                seg_by_doc[s.document_id] = s
        meta_by_doc: dict[uuid.UUID, DocumentMetadata] = {}
        for m in metas:
            if m.document_id not in meta_by_doc:
                meta_by_doc[m.document_id] = m

        cls_correct = 0
        cls_total = 0
        cls_by_type: dict[str, dict[str, int]] = defaultdict(lambda: {"correct": 0, "total": 0})
        field_hits = {"doc_identifier": [0, 0], "organization": [0, 0], "effective_date": [0, 0]}

        # Check classification accuracy across all 105 docs using compliance dataset if available
        comp_path = Path(self.settings.EVALUATION_DATASETS_DIR) / "phase5_compliance_eval.json"
        if comp_path.is_file():
            comp_items = json.loads(comp_path.read_text(encoding="utf-8")).get("items", [])
            for cit in comp_items:
                d = doc_by_name.get(cit["filename"])
                if not d:
                    continue
                seg = seg_by_doc.get(d.id)
                pred_type = seg.doc_type if seg else "unknown"
                exp_type = cit["doc_type"]
                cls_total += 1
                cls_by_type[exp_type]["total"] += 1
                if pred_type == exp_type:
                    cls_correct += 1
                    cls_by_type[exp_type]["correct"] += 1

        for it in items:
            d = doc_by_name.get(it["filename"])
            if not d:
                continue
            m = meta_by_doc.get(d.id)
            if not m:
                continue
            if it["expected_doc_identifier"] is not None:
                field_hits["doc_identifier"][1] += 1
                if (m.doc_identifier or "").strip().upper() == it["expected_doc_identifier"].strip().upper():
                    field_hits["doc_identifier"][0] += 1
            if it["expected_organization"] is not None:
                field_hits["organization"][1] += 1
                if (m.organization or "").strip().lower() == it["expected_organization"].strip().lower():
                    field_hits["organization"][0] += 1
            if it["expected_effective_date"] is not None:
                field_hits["effective_date"][1] += 1
                eff_str = m.effective_date.isoformat() if m.effective_date else ""
                if eff_str == it["expected_effective_date"]:
                    field_hits["effective_date"][0] += 1

        metadata_accuracy = {
            k: {
                "correct": v[0],
                "total": v[1],
                "accuracy": round(v[0] / v[1], 4) if v[1] > 0 else None,
            }
            for k, v in field_hits.items()
        }

        summary = {
            "dataset_version": raw_ds.get("dataset_version", "phase5-ocr-di-v1"),
            "evaluated_at": datetime.now(UTC).isoformat(),
            "ocr_engines": ocr_results,
            "classification": {
                "evaluated_docs": cls_total,
                "correct": cls_correct,
                "accuracy": round(cls_correct / cls_total, 4) if cls_total else None,
                "per_type": {
                    k: {
                        **v,
                        "accuracy": round(v["correct"] / v["total"], 4) if v["total"] else None,
                    }
                    for k, v in sorted(cls_by_type.items())
                },
            },
            "metadata_extraction": metadata_accuracy,
        }

        if persist_run:
            run = EvaluationRun(
                workspace_id=workspace_id,
                suite="phase5_ocr_di",
                dataset_version=summary["dataset_version"],
                config_snapshot={"engines": engine_list, "ocr_pages": len(ocr_items)},
                summary_metrics=summary,
                status="COMPLETED",
            )
            self.db.add(run)
            self.db.flush()
            for eng, data in ocr_results.items():
                if data.get("mean_cer") is not None:
                    self.db.add(
                        EvaluationResult(
                            run_id=run.id,
                            item_key="ocr_subset",
                            variant=eng,
                            metric_name="mean_cer",
                            metric_value=float(data["mean_cer"]),
                            details={},
                        )
                    )
            self.db.commit()
            summary["run_id"] = str(run.id)

        return summary
