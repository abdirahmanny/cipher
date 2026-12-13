"""Phase 5 Expanded Retrieval Benchmarking Service (Dev & Held-Out Splits)."""

from __future__ import annotations

import json
import statistics
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError, ValidationError
from app.models.document import Document
from app.models.evaluation import EvaluationResult, EvaluationRun
from app.models.rag import DocumentChunk
from app.schemas.rag import MetadataFiltersInput
from app.services.benchmark.comparative_evaluation import (
    _percentile,
    compute_hit_rate_at_k,
    compute_ndcg_at_k,
)
from app.services.benchmark.rag_evaluation import (
    compute_mrr,
    compute_precision_at_k,
    compute_recall_at_k,
)
from app.services.embeddings.base import EmbeddingProvider
from app.services.embeddings.factory import get_embedding_provider
from app.services.retrieval.reranker import RerankerProvider
from app.services.retrieval.service import SemanticRetrievalService


def _mean_or_none(vals: list[float]) -> float | None:
    return round(statistics.mean(vals), 4) if vals else None


class Phase5RetrievalEvalService:
    """Evaluates retrieval strategies across 105-doc / 1,000+ chunk splits without mutating historical runs."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        *,
        embedding_provider: EmbeddingProvider | None = None,
        reranker_provider: RerankerProvider | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.embedding_provider = embedding_provider or get_embedding_provider(settings)
        self.retrieval_service = SemanticRetrievalService(
            db,
            settings,
            embedding_provider=self.embedding_provider,
            reranker_provider=reranker_provider,
        )

    def run_benchmark(
        self,
        *,
        workspace_id: uuid.UUID,
        isolation_workspace_id: uuid.UUID,
        dataset_filename: str = "phase5_heldout_eval.json",
        strategies: list[str] | None = None,
        top_k: int = 10,
        rrf_k: int = 60,
        rerank_candidates: int = 10,
        use_hnsw: bool | None = None,
        hnsw_ef_search: int | None = None,
        persist_run: bool = True,
        suite_name: str = "phase5_retrieval",
    ) -> dict[str, Any]:
        ds_path = Path(self.settings.EVALUATION_DATASETS_DIR) / dataset_filename
        if not ds_path.is_file():
            raise NotFoundError(f"Dataset not found at '{ds_path}'.")
        raw = json.loads(ds_path.read_text(encoding="utf-8"))
        items = raw.get("items", [])
        if not items:
            raise ValidationError(f"Dataset '{dataset_filename}' contains zero items.")

        doc_count = int(
            self.db.scalar(select(func.count()).where(Document.workspace_id == workspace_id)) or 0
        )
        chunk_count = int(
            self.db.scalar(select(func.count()).where(DocumentChunk.workspace_id == workspace_id)) or 0
        )

        selected = strategies or [
            "keyword",
            "vector",
            "metadata_filtered",
            "hybrid_rrf",
            "hybrid_rerank",
        ]

        strategy_reports: dict[str, Any] = {}
        for strategy in selected:
            r1, r3, r5, r10 = [], [], [], []
            p1, p3, p5, p10 = [], [], [], []
            mrrs, ndcg5, ndcg10, hit1, hit5, hit10 = [], [], [], [], [], []
            all_latencies: list[float] = []
            cold_latency: float | None = None
            iso_pass = 0
            iso_total = 0
            unans_top_sims: list[float] = []

            by_category: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
            by_difficulty: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
            by_doctype: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))

            for idx, item in enumerate(items):
                target_ws = (
                    isolation_workspace_id if item.get("target_empty_workspace") else workspace_id
                )
                filters_obj = (
                    MetadataFiltersInput(**item["metadata_filters"])
                    if strategy == "metadata_filtered" and item.get("metadata_filters")
                    else None
                )
                search_res = self.retrieval_service.search(
                    workspace_id=target_ws,
                    query=str(item["question"]),
                    strategy=strategy,  # type: ignore[arg-type]
                    top_k=top_k,
                    min_similarity=0.0,
                    rrf_k=rrf_k,
                    rerank_candidates=rerank_candidates,
                    filters=filters_obj,
                    apply_inferred_filters=(strategy == "metadata_filtered" and filters_obj is None),
                    use_cache=False,
                    use_hnsw=use_hnsw,
                    hnsw_ef_search=hnsw_ef_search,
                )
                if idx == 0:
                    cold_latency = search_res.retrieval_latency_ms
                else:
                    all_latencies.append(search_res.retrieval_latency_ms)

                retrieved_docs: list[str] = []
                for r in search_res.results:
                    fname = (r.metadata or {}).get("filename") or r.document_title or str(r.document_id)
                    retrieved_docs.append(str(fname))

                if item.get("target_empty_workspace"):
                    iso_total += 1
                    if len(retrieved_docs) == 0:
                        iso_pass += 1
                    continue

                if not item.get("answerable", True):
                    top_sim = search_res.results[0].similarity_score if search_res.results else 0.0
                    unans_top_sims.append(top_sim)
                    continue

                exp = set(item.get("expected_doc_filenames", []))
                val_r1 = compute_recall_at_k(exp, retrieved_docs[:1])
                val_r3 = compute_recall_at_k(exp, retrieved_docs[:3])
                val_r5 = compute_recall_at_k(exp, retrieved_docs[:5])
                val_r10 = compute_recall_at_k(exp, retrieved_docs[:10])
                val_p1 = compute_precision_at_k(exp, retrieved_docs[:1])
                val_p3 = compute_precision_at_k(exp, retrieved_docs[:3])
                val_p5 = compute_precision_at_k(exp, retrieved_docs[:5])
                val_p10 = compute_precision_at_k(exp, retrieved_docs[:10])
                val_mrr = compute_mrr(exp, retrieved_docs)
                val_ndcg5 = compute_ndcg_at_k(exp, retrieved_docs, 5)
                val_ndcg10 = compute_ndcg_at_k(exp, retrieved_docs, 10)
                val_h1 = compute_hit_rate_at_k(exp, retrieved_docs, 1)
                val_h5 = compute_hit_rate_at_k(exp, retrieved_docs, 5)
                val_h10 = compute_hit_rate_at_k(exp, retrieved_docs, 10)

                r1.append(val_r1)
                r3.append(val_r3)
                r5.append(val_r5)
                r10.append(val_r10)
                p1.append(val_p1)
                p3.append(val_p3)
                p5.append(val_p5)
                p10.append(val_p10)
                mrrs.append(val_mrr)
                ndcg5.append(val_ndcg5)
                ndcg10.append(val_ndcg10)
                hit1.append(val_h1)
                hit5.append(val_h5)
                hit10.append(val_h10)

                cat = str(item.get("category", "unknown"))
                diff = str(item.get("difficulty", "medium"))
                dt = str(item.get("doc_type", "unknown"))
                for grp, key in ((by_category, cat), (by_difficulty, diff), (by_doctype, dt)):
                    grp[key]["r1"].append(val_r1)
                    grp[key]["r5"].append(val_r5)
                    grp[key]["mrr"].append(val_mrr)
                    grp[key]["ndcg5"].append(val_ndcg5)

            warm_vals = all_latencies or ([cold_latency] if cold_latency is not None else [0.0])
            strategy_reports[strategy] = {
                "strategy": strategy,
                "answerable_questions": len(mrrs),
                "unanswerable_questions": len(unans_top_sims),
                "recall_at_1": _mean_or_none(r1),
                "recall_at_3": _mean_or_none(r3),
                "recall_at_5": _mean_or_none(r5),
                "recall_at_10": _mean_or_none(r10),
                "precision_at_1": _mean_or_none(p1),
                "precision_at_3": _mean_or_none(p3),
                "precision_at_5": _mean_or_none(p5),
                "precision_at_10": _mean_or_none(p10),
                "mrr": _mean_or_none(mrrs),
                "ndcg_at_5": _mean_or_none(ndcg5),
                "ndcg_at_10": _mean_or_none(ndcg10),
                "hit_rate_at_1": _mean_or_none(hit1),
                "hit_rate_at_5": _mean_or_none(hit5),
                "hit_rate_at_10": _mean_or_none(hit10),
                "cold_latency_ms": round(cold_latency or 0.0, 2),
                "mean_latency_ms": round(statistics.mean(warm_vals), 2),
                "median_latency_ms": round(statistics.median(warm_vals), 2),
                "p95_latency_ms": _percentile(warm_vals, 95),
                "p99_latency_ms": _percentile(warm_vals, 99),
                "workspace_isolation_pass_rate": round(iso_pass / iso_total, 4) if iso_total else 1.0,
                "unanswerable_mean_top_similarity": _mean_or_none(unans_top_sims),
                "by_category": {
                    k: {
                        "count": len(v["mrr"]),
                        "recall_at_1": _mean_or_none(v["r1"]),
                        "recall_at_5": _mean_or_none(v["r5"]),
                        "mrr": _mean_or_none(v["mrr"]),
                        "ndcg_at_5": _mean_or_none(v["ndcg5"]),
                    }
                    for k, v in sorted(by_category.items())
                },
                "by_difficulty": {
                    k: {
                        "count": len(v["mrr"]),
                        "recall_at_1": _mean_or_none(v["r1"]),
                        "recall_at_5": _mean_or_none(v["r5"]),
                        "mrr": _mean_or_none(v["mrr"]),
                    }
                    for k, v in sorted(by_difficulty.items())
                },
                "by_doc_type": {
                    k: {
                        "count": len(v["mrr"]),
                        "recall_at_5": _mean_or_none(v["r5"]),
                        "mrr": _mean_or_none(v["mrr"]),
                    }
                    for k, v in sorted(by_doctype.items())
                },
            }

        summary = {
            "dataset_version": raw.get("dataset_version", dataset_filename),
            "dataset_filename": dataset_filename,
            "evaluated_at": datetime.now(UTC).isoformat(),
            "corpus_snapshot": {
                "workspace_id": str(workspace_id),
                "document_count": doc_count,
                "indexed_chunk_count": chunk_count,
            },
            "config": {
                "top_k": top_k,
                "rrf_k": rrf_k,
                "rerank_candidates": rerank_candidates,
                "use_hnsw": use_hnsw,
                "hnsw_ef_search": hnsw_ef_search,
                "embedding_model": self.embedding_provider.model_name,
                "reranker_model": self.settings.HF_RERANKER_MODEL,
            },
            "strategy_summaries": strategy_reports,
        }

        if persist_run:
            run = EvaluationRun(
                workspace_id=workspace_id,
                suite=suite_name,
                dataset_version=summary["dataset_version"],
                config_snapshot=summary["config"],
                summary_metrics=summary,
                status="COMPLETED",
            )
            self.db.add(run)
            self.db.flush()
            for strat, data in strategy_reports.items():
                for mk in ("recall_at_1", "recall_at_5", "mrr", "ndcg_at_5", "mean_latency_ms", "p95_latency_ms"):
                    val = data.get(mk)
                    if val is not None:
                        self.db.add(
                            EvaluationResult(
                                run_id=run.id,
                                item_key="heldout_summary",
                                variant=strat,
                                metric_name=mk,
                                metric_value=float(val),
                                details={},
                            )
                        )
            self.db.commit()
            summary["run_id"] = str(run.id)

        return summary
