import json
import math
import statistics
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models.document import Document
from app.models.evaluation import EvaluationResult, EvaluationRun
from app.repositories.rag_repo import ChunkRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.rag import MetadataFiltersInput, RetrievalStrategy, StrategyBenchmarkMetrics
from app.services.benchmark.rag_evaluation import (
    compute_mrr,
    compute_precision_at_k,
    compute_recall_at_k,
)
from app.services.embeddings.base import EmbeddingProvider
from app.services.embeddings.factory import get_embedding_provider
from app.services.retrieval.reranker import RerankerProvider
from app.services.retrieval.service import SemanticRetrievalService

logger = get_logger(__name__)


def compute_ndcg_at_k(expected_docs: set[str], retrieved_docs: list[str], k: int) -> float:
    """Binary doc-level nDCG@K counting each expected document at most once at its earliest rank."""
    if not expected_docs:
        return 1.0
    if k <= 0 or not retrieved_docs:
        return 0.0

    seen_relevant: set[str] = set()
    dcg = 0.0
    for idx, doc_name in enumerate(retrieved_docs[:k], start=1):
        if doc_name in expected_docs and doc_name not in seen_relevant:
            seen_relevant.add(doc_name)
            dcg += 1.0 / math.log2(idx + 1)

    ideal_hits = min(len(expected_docs), k)
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
    if idcg <= 0.0:
        return 0.0
    return round(dcg / idcg, 4)


def compute_hit_rate_at_k(expected_docs: set[str], retrieved_docs: list[str], k: int) -> float:
    if not expected_docs:
        return 1.0
    return 1.0 if any(d in expected_docs for d in retrieved_docs[:k]) else 0.0


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(float(ordered[lo]), 2)
    frac = idx - lo
    return round(float(ordered[lo] + (ordered[hi] - ordered[lo]) * frac), 2)


class ComparativeEvaluationService:
    """Reproducible Phase 3 multi-strategy comparative retrieval benchmark runner."""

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

    def _resolve_dataset(self, dataset_path: str | None) -> Path:
        if dataset_path:
            p = Path(dataset_path)
            if not p.is_absolute():
                p = Path(self.settings.EVALUATION_DATASETS_DIR) / dataset_path
        else:
            p = Path(self.settings.EVALUATION_DATASETS_DIR) / "phase3_rag_eval.json"
        p = p.resolve()
        if not p.is_file():
            raise NotFoundError(f"Comparative evaluation dataset not found at '{p}'.")
        return p

    def _evaluate_single_strategy(
        self,
        *,
        strategy: RetrievalStrategy,
        items: list[dict[str, Any]],
        workspace_id: uuid.UUID,
        empty_ws_id: uuid.UUID,
        filename_by_doc_id: dict[uuid.UUID, str],
        max_k: int,
        keyword_candidates: int,
        vector_candidates: int,
        rrf_k: int,
        rerank_candidates: int,
        capture_per_question: bool = False,
    ) -> tuple[StrategyBenchmarkMetrics, list[dict[str, Any]]]:
        answerable_rows: list[dict[str, Any]] = []
        latencies: list[float] = []
        rerank_overheads: list[float] = []
        iso_passes = 0
        iso_total = 0
        unans_empty = 0
        unans_total = 0

        for item in items:
            qid = str(item["question_id"])
            category = str(item["category"])
            question = str(item["question"])
            expected_docs = list(item.get("expected_doc_filenames", []))
            expected_set = set(expected_docs)
            answerable = bool(item.get("answerable", True))
            is_iso = bool(item.get("target_empty_workspace", False))
            target_ws = empty_ws_id if is_iso else workspace_id

            filters_obj: MetadataFiltersInput | None = None
            use_inferred = strategy == "metadata_filtered"
            if strategy == "metadata_filtered" and item.get("metadata_filters"):
                filters_obj = MetadataFiltersInput(**item["metadata_filters"])

            search_res = self.retrieval_service.search(
                workspace_id=target_ws,
                query=question,
                strategy=strategy,
                top_k=max_k,
                min_similarity=0.0,
                keyword_candidates=keyword_candidates,
                vector_candidates=vector_candidates,
                rrf_k=rrf_k,
                rerank_candidates=rerank_candidates,
                apply_inferred_filters=use_inferred,
                filters=filters_obj,
            )

            retrieved_files = [
                filename_by_doc_id.get(r.document_id, str(r.document_id))
                for r in search_res.results
            ]
            latencies.append(float(search_res.retrieval_latency_ms))
            if search_res.trace and "rerank_ms" in search_res.trace.stage_latencies:
                rerank_overheads.append(float(search_res.trace.stage_latencies["rerank_ms"]))

            if is_iso:
                iso_total += 1
                if len(retrieved_files) == 0:
                    iso_passes += 1
            elif not answerable:
                unans_total += 1
                # Count how often empty or low top similarity occurred
                top_sim = search_res.results[0].similarity_score if search_res.results else 0.0
                if len(retrieved_files) == 0 or (strategy == "vector" and top_sim < 0.55):
                    unans_empty += 1
            else:
                row = {
                    "question_id": qid,
                    "category": category,
                    "expected_docs": expected_docs,
                    "retrieved_docs": retrieved_files,
                    "r1": compute_recall_at_k(expected_set, retrieved_files[:1]),
                    "r3": compute_recall_at_k(expected_set, retrieved_files[:3]),
                    "r5": compute_recall_at_k(expected_set, retrieved_files[:5]),
                    "r10": compute_recall_at_k(expected_set, retrieved_files[:10]),
                    "p1": compute_precision_at_k(expected_set, retrieved_files[:1]),
                    "p3": compute_precision_at_k(expected_set, retrieved_files[:3]),
                    "p5": compute_precision_at_k(expected_set, retrieved_files[:5]),
                    "p10": compute_precision_at_k(expected_set, retrieved_files[:10]),
                    "mrr": compute_mrr(expected_set, retrieved_files[:max_k]),
                    "ndcg5": compute_ndcg_at_k(expected_set, retrieved_files, 5),
                    "ndcg10": compute_ndcg_at_k(expected_set, retrieved_files, 10),
                    "hit5": compute_hit_rate_at_k(expected_set, retrieved_files, 5),
                    "latency_ms": float(search_res.retrieval_latency_ms),
                    "fallback_used": bool(search_res.rerank_fallback_used),
                }
                answerable_rows.append(row)

        def avg(key: str) -> float | None:
            if not answerable_rows:
                return None
            return round(sum(r[key] for r in answerable_rows) / len(answerable_rows), 4)

        notes = None
        if strategy == "metadata_filtered":
            notes = (
                "Reported separately: receives explicit metadata_filters when annotated in the dataset "
                "plus deterministic query analysis inferred filters."
            )
        elif strategy == "hybrid_rerank" and any(r["fallback_used"] for r in answerable_rows):
            notes = "Reranker fallback occurred on one or more queries; see traces for details."

        metrics = StrategyBenchmarkMetrics(
            strategy=strategy,
            answerable_questions=len(answerable_rows),
            unanswerable_questions=unans_total,
            recall_at_1=avg("r1"),
            recall_at_3=avg("r3"),
            recall_at_5=avg("r5"),
            recall_at_10=avg("r10"),
            precision_at_1=avg("p1"),
            precision_at_3=avg("p3"),
            precision_at_5=avg("p5"),
            precision_at_10=avg("p10"),
            mrr=avg("mrr"),
            ndcg_at_5=avg("ndcg5"),
            ndcg_at_10=avg("ndcg10"),
            hit_rate_at_5=avg("hit5"),
            mean_latency_ms=round(statistics.mean(latencies), 2) if latencies else 0.0,
            median_latency_ms=round(statistics.median(latencies), 2) if latencies else 0.0,
            p95_latency_ms=_percentile(latencies, 95.0),
            mean_rerank_overhead_ms=(
                round(statistics.mean(rerank_overheads), 2) if rerank_overheads else 0.0
            ),
            workspace_isolation_pass_rate=(
                round(iso_passes / iso_total, 4) if iso_total else None
            ),
            unanswerable_empty_rate=(
                round(unans_empty / unans_total, 4) if unans_total else None
            ),
            notes=notes,
        )
        return metrics, (answerable_rows if capture_per_question else [])

    def run_comparative(
        self,
        *,
        workspace_id: uuid.UUID,
        strategies: list[RetrievalStrategy] | None = None,
        top_k_values: list[int] | None = None,
        final_top_k: int = 5,
        keyword_candidates: int = 20,
        vector_candidates: int = 20,
        rrf_k: int = 60,
        rerank_candidates: int = 15,
        dataset_path: str | None = None,
        save_report: bool = True,
    ) -> tuple[EvaluationRun, dict[str, StrategyBenchmarkMetrics]]:
        ds_path = self._resolve_dataset(dataset_path)
        dataset = json.loads(ds_path.read_text(encoding="utf-8"))
        items = dataset.get("items", [])
        if not items:
            raise ValidationError("Comparative evaluation dataset contains no items.")
        dataset_version = str(dataset.get("dataset_version", "phase3-synthetic-rag-v1"))

        active_strategies: list[RetrievalStrategy] = strategies or [
            "keyword",
            "vector",
            "metadata_filtered",
            "hybrid_rrf",
            "hybrid_rerank",
        ]
        max_k = max([10, final_top_k, *(top_k_values or [1, 3, 5, 10])])

        ws_repo = WorkspaceRepository(self.db)
        empty_ws = ws_repo.get_by_slug("eval-empty-isolation-ws")
        if empty_ws is None:
            empty_ws = ws_repo.create(
                name="Eval Empty Isolation Workspace",
                slug="eval-empty-isolation-ws",
                description="Empty workspace used to verify cross-workspace retrieval isolation.",
            )
            self.db.commit()

        docs = list(
            self.db.scalars(
                select(Document).where(Document.workspace_id == workspace_id)
            ).all()
        )
        filename_by_doc_id = {d.id: d.original_filename for d in docs}
        chunk_count = sum(
            ChunkRepository(self.db).count_for_document(workspace_id, d.id) for d in docs
        )
        corpus_snapshot = {
            "document_count": len(docs),
            "indexed_chunk_count": chunk_count,
            "filenames": sorted(d.original_filename for d in docs),
        }

        config_snapshot = {
            "strategies": active_strategies,
            "top_k_values": top_k_values or [1, 3, 5, 10],
            "final_top_k": final_top_k,
            "keyword_candidates": keyword_candidates,
            "vector_candidates": vector_candidates,
            "rrf_k": rrf_k,
            "rerank_candidates": rerank_candidates,
            "embedding_model": self.embedding_provider.model_name,
            "embedding_version": self.embedding_provider.model_version,
            "reranker_model": self.settings.HF_RERANKER_MODEL,
            "corpus_snapshot": corpus_snapshot,
        }

        run = EvaluationRun(
            workspace_id=workspace_id,
            suite="retrieval_phase3_comparative",
            dataset_version=dataset_version,
            config_snapshot=config_snapshot,
            summary_metrics={},
            status="RUNNING",
        )
        self.db.add(run)
        self.db.flush()

        strategy_summaries: dict[str, StrategyBenchmarkMetrics] = {}
        per_question_by_strategy: dict[str, list[dict[str, Any]]] = {}

        for strat in active_strategies:
            metrics, rows = self._evaluate_single_strategy(
                strategy=strat,
                items=items,
                workspace_id=workspace_id,
                empty_ws_id=empty_ws.id,
                filename_by_doc_id=filename_by_doc_id,
                max_k=max_k,
                keyword_candidates=keyword_candidates,
                vector_candidates=vector_candidates,
                rrf_k=rrf_k,
                rerank_candidates=rerank_candidates,
                capture_per_question=True,
            )
            strategy_summaries[strat] = metrics
            per_question_by_strategy[strat] = rows

            for metric_key in (
                "recall_at_1",
                "recall_at_3",
                "recall_at_5",
                "recall_at_10",
                "precision_at_5",
                "mrr",
                "ndcg_at_5",
                "hit_rate_at_5",
                "mean_latency_ms",
                "p95_latency_ms",
            ):
                val = getattr(metrics, metric_key)
                self.db.add(
                    EvaluationResult(
                        run_id=run.id,
                        item_key=strat,
                        variant=strat,
                        metric_name=metric_key,
                        metric_value=float(val) if val is not None else None,
                        details={"strategy": strat},
                    )
                )

        # Build pairwise wins/losses & failure analysis
        error_analysis = self._build_failure_analysis(per_question_by_strategy)
        category_breakdown = self._build_category_breakdown(per_question_by_strategy)

        run.summary_metrics = {
            "total_dataset_items": len(items),
            "strategy_summaries": {
                k: v.model_dump(mode="json") for k, v in strategy_summaries.items()
            },
            "category_recall5_breakdown": category_breakdown,
            "failure_analysis": error_analysis,
            "corpus_snapshot": corpus_snapshot,
        }
        run.status = "SUCCEEDED"
        self.db.commit()
        self.db.refresh(run)

        if save_report:
            report_dir = Path(self.settings.EVALUATION_REPORTS_DIR)
            report_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
            out_json = report_dir / f"phase3_comparative_{ts}.json"
            out_json.write_text(
                json.dumps(
                    {
                        "run_id": str(run.id),
                        "dataset_version": dataset_version,
                        "config_snapshot": config_snapshot,
                        "summary_metrics": run.summary_metrics,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

        return run, strategy_summaries

    def _build_category_breakdown(
        self, per_question_by_strategy: dict[str, list[dict[str, Any]]]
    ) -> dict[str, dict[str, float]]:
        breakdown: dict[str, dict[str, float]] = {}
        for strat, rows in per_question_by_strategy.items():
            by_cat: dict[str, list[float]] = {}
            for r in rows:
                by_cat.setdefault(r["category"], []).append(r["r5"])
            breakdown[strat] = {
                cat: round(sum(vals) / len(vals), 4) for cat, vals in sorted(by_cat.items())
            }
        return breakdown

    def _build_failure_analysis(
        self, per_question_by_strategy: dict[str, list[dict[str, Any]]]
    ) -> dict[str, Any]:
        kw_map = {r["question_id"]: r for r in per_question_by_strategy.get("keyword", [])}
        vec_map = {r["question_id"]: r for r in per_question_by_strategy.get("vector", [])}
        rrf_map = {r["question_id"]: r for r in per_question_by_strategy.get("hybrid_rrf", [])}
        rr_map = {r["question_id"]: r for r in per_question_by_strategy.get("hybrid_rerank", [])}

        kw_wins_vs_vec = []
        vec_wins_vs_kw = []
        rrf_wins_vs_both = []
        rerank_improves_vs_rrf = []
        rerank_worsens_vs_rrf = []
        missed_by_all = []

        for qid, vec_r in vec_map.items():
            kw_r = kw_map.get(qid)
            rrf_r = rrf_map.get(qid)
            rr_r = rr_map.get(qid)
            if kw_r:
                if kw_r["mrr"] > vec_r["mrr"] + 0.05 or kw_r["r5"] > vec_r["r5"]:
                    kw_wins_vs_vec.append(
                        {
                            "question_id": qid,
                            "keyword_mrr": kw_r["mrr"],
                            "vector_mrr": vec_r["mrr"],
                            "keyword_r5": kw_r["r5"],
                            "vector_r5": vec_r["r5"],
                        }
                    )
                elif vec_r["mrr"] > kw_r["mrr"] + 0.05 or vec_r["r5"] > kw_r["r5"]:
                    vec_wins_vs_kw.append(
                        {
                            "question_id": qid,
                            "vector_mrr": vec_r["mrr"],
                            "keyword_mrr": kw_r["mrr"],
                            "vector_r5": vec_r["r5"],
                            "keyword_r5": kw_r["r5"],
                        }
                    )
            if rrf_r and kw_r:
                best_single = max(vec_r["r5"], kw_r["r5"])
                best_single_mrr = max(vec_r["mrr"], kw_r["mrr"])
                if rrf_r["r5"] > best_single or rrf_r["mrr"] > best_single_mrr:
                    rrf_wins_vs_both.append(
                        {
                            "question_id": qid,
                            "rrf_r5": rrf_r["r5"],
                            "best_single_r5": best_single,
                            "rrf_mrr": rrf_r["mrr"],
                            "best_single_mrr": best_single_mrr,
                        }
                    )
            if rrf_r and rr_r:
                if rr_r["mrr"] > rrf_r["mrr"] + 0.01 or rr_r["r5"] > rrf_r["r5"]:
                    rerank_improves_vs_rrf.append(
                        {
                            "question_id": qid,
                            "rrf_mrr": rrf_r["mrr"],
                            "rerank_mrr": rr_r["mrr"],
                            "rrf_r5": rrf_r["r5"],
                            "rerank_r5": rr_r["r5"],
                        }
                    )
                elif rr_r["mrr"] + 0.01 < rrf_r["mrr"] or rr_r["r5"] < rrf_r["r5"]:
                    rerank_worsens_vs_rrf.append(
                        {
                            "question_id": qid,
                            "rrf_mrr": rrf_r["mrr"],
                            "rerank_mrr": rr_r["mrr"],
                            "rrf_r5": rrf_r["r5"],
                            "rerank_r5": rr_r["r5"],
                        }
                    )
            if rr_r and rr_r["r5"] == 0.0 and vec_r["r5"] == 0.0 and (not kw_r or kw_r["r5"] == 0.0):
                missed_by_all.append(qid)

        return {
            "keyword_outperforms_vector_count": len(kw_wins_vs_vec),
            "keyword_outperforms_vector_examples": kw_wins_vs_vec[:5],
            "vector_outperforms_keyword_count": len(vec_wins_vs_kw),
            "vector_outperforms_keyword_examples": vec_wins_vs_kw[:5],
            "hybrid_rrf_improves_count": len(rrf_wins_vs_both),
            "hybrid_rrf_improves_examples": rrf_wins_vs_both[:5],
            "reranker_improves_count": len(rerank_improves_vs_rrf),
            "reranker_improves_examples": rerank_improves_vs_rrf[:5],
            "reranker_worsens_count": len(rerank_worsens_vs_rrf),
            "reranker_worsens_examples": rerank_worsens_vs_rrf[:5],
            "missed_by_all_r5": missed_by_all,
        }
