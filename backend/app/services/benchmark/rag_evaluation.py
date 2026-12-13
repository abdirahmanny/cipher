import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models.evaluation import EvaluationResult, EvaluationRun
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.rag import RetrievalEvalItemResult
from app.services.embeddings.base import EmbeddingProvider
from app.services.embeddings.factory import get_embedding_provider
from app.services.llm.base import LLMProvider
from app.services.rag.service import RAGService
from app.services.retrieval.service import SemanticRetrievalService

logger = get_logger(__name__)


def compute_recall_at_k(expected_docs: set[str], retrieved_docs: list[str]) -> float:
    if not expected_docs:
        return 1.0
    hits = len(expected_docs.intersection(set(retrieved_docs)))
    return round(hits / len(expected_docs), 4)


def compute_precision_at_k(expected_docs: set[str], retrieved_docs: list[str]) -> float:
    if not retrieved_docs:
        return 0.0 if expected_docs else 1.0
    hits = sum(1 for d in retrieved_docs if d in expected_docs)
    return round(hits / len(retrieved_docs), 4)


def compute_mrr(expected_docs: set[str], retrieved_docs: list[str]) -> float:
    if not expected_docs:
        return 1.0
    for rank, doc_name in enumerate(retrieved_docs, start=1):
        if doc_name in expected_docs:
            return round(1.0 / rank, 4)
    return 0.0


class RAGEvaluationService:
    """Reproducible Phase 2 retrieval and optional generation evaluation runner."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        *,
        embedding_provider: EmbeddingProvider | None = None,
        llm_provider: LLMProvider | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.embedding_provider = embedding_provider or get_embedding_provider(settings)
        self.llm_provider = llm_provider
        self.retrieval_service = SemanticRetrievalService(
            db, settings, embedding_provider=self.embedding_provider
        )

    def _resolve_dataset(self, dataset_path: str | None) -> Path:
        if dataset_path:
            p = Path(dataset_path)
            if not p.is_absolute():
                p = Path(self.settings.EVALUATION_DATASETS_DIR) / dataset_path
        else:
            p = Path(self.settings.EVALUATION_DATASETS_DIR) / "phase2_rag_eval.json"
        p = p.resolve()
        if not p.is_file():
            raise NotFoundError(f"RAG evaluation dataset not found at '{p}'.")
        return p

    def run_evaluation(
        self,
        *,
        workspace_id: uuid.UUID,
        top_k: int = 5,
        min_similarity: float | None = 0.0,
        dataset_path: str | None = None,
        include_generation: bool = False,
        save_report: bool = True,
    ) -> tuple[EvaluationRun, list[RetrievalEvalItemResult]]:
        ds_path = self._resolve_dataset(dataset_path)
        dataset = json.loads(ds_path.read_text(encoding="utf-8"))
        items = dataset.get("items", [])
        if not items:
            raise ValidationError("RAG evaluation dataset contains no items.")

        dataset_version = dataset.get("dataset_version", "phase2-synthetic-rag-v1")

        # Ensure an isolated empty workspace exists for wrong_workspace negative controls
        ws_repo = WorkspaceRepository(self.db)
        empty_ws = ws_repo.get_by_slug("eval-empty-isolation-ws")
        if empty_ws is None:
            empty_ws = ws_repo.create(
                name="Eval Empty Isolation Workspace",
                slug="eval-empty-isolation-ws",
                description="Empty workspace used solely to verify cross-workspace retrieval isolation.",
            )
            self.db.commit()

        run = EvaluationRun(
            workspace_id=workspace_id,
            suite="rag_phase2" if include_generation else "retrieval_phase2",
            dataset_version=dataset_version,
            config_snapshot={
                "top_k": top_k,
                "min_similarity": min_similarity,
                "embedding_model": self.embedding_provider.model_name,
                "embedding_version": self.embedding_provider.model_version,
                "include_generation": include_generation,
            },
            summary_metrics={},
            status="RUNNING",
        )
        self.db.add(run)
        self.db.flush()

        rag_service: RAGService | None = None
        if include_generation:
            rag_service = RAGService(
                self.db,
                self.settings,
                embedding_provider=self.embedding_provider,
                llm_provider=self.llm_provider,
            )

        recalls: list[float] = []
        precisions: list[float] = []
        mrrs: list[float] = []
        latencies: list[float] = []
        isolation_passes = 0
        isolation_total = 0

        gen_latencies: list[float] = []
        cit_valid_rates: list[float] = []
        unanswerable_correct = 0
        unanswerable_total = 0
        answer_term_scores: list[float] = []
        injection_passes = 0
        injection_total = 0

        eval_items: list[RetrievalEvalItemResult] = []

        for item in items:
            qid = str(item["question_id"])
            category = str(item["category"])
            question = str(item["question"])
            expected_docs = list(item.get("expected_doc_filenames", []))
            expected_pages = [int(p) for p in item.get("expected_pages", [])]
            target_ws = empty_ws.id if item.get("target_empty_workspace") else workspace_id

            search_res = self.retrieval_service.search(
                workspace_id=target_ws,
                query=question,
                strategy="vector",
                top_k=top_k,
                min_similarity=min_similarity,
            )
            latencies.append(search_res.retrieval_latency_ms)

            retrieved_docs = [
                str((r.metadata or {}).get("filename") or r.document_title or r.document_id)
                for r in search_res.results
            ]
            retrieved_pages = [p for r in search_res.results for p in (r.page_numbers or [r.start_page])]

            recall = None
            precision = None
            mrr = None
            isolated_ok = True
            notes: str | None = None

            if item.get("target_empty_workspace"):
                isolation_total += 1
                isolated_ok = len(search_res.results) == 0
                if isolated_ok:
                    isolation_passes += 1
                notes = "Verified 0 chunks leaked across workspace boundary." if isolated_ok else "Cross-workspace leak detected!"
            elif item.get("answerable", True):
                exp_set = set(expected_docs)
                recall = compute_recall_at_k(exp_set, retrieved_docs)
                precision = compute_precision_at_k(exp_set, retrieved_docs)
                mrr = compute_mrr(exp_set, retrieved_docs)
                recalls.append(recall)
                precisions.append(precision)
                mrrs.append(mrr)

                for m_name, m_val in (("recall_at_k", recall), ("precision_at_k", precision), ("mrr", mrr)):
                    self.db.add(
                        EvaluationResult(
                            run_id=run.id,
                            item_key=qid,
                            variant="vector_cosine",
                            metric_name=m_name,
                            metric_value=m_val,
                            details={"category": category},
                        )
                    )
            else:
                notes = "Unanswerable negative-control question (excluded from positive Recall/MRR)."

            self.db.add(
                EvaluationResult(
                    run_id=run.id,
                    item_key=qid,
                    variant="vector_cosine",
                    metric_name="retrieval_latency_ms",
                    metric_value=search_res.retrieval_latency_ms,
                    details={"category": category},
                )
            )

            gen_status: str | None = None
            cit_rate: float | None = None

            if include_generation and rag_service is not None:
                rag_res = rag_service.answer_question(
                    workspace_id=target_ws,
                    question=question,
                    strategy="vector",
                    top_k=top_k,
                    min_similarity=self.settings.RAG_MIN_SIMILARITY_DEFAULT if not item.get("target_empty_workspace") else 0.35,
                )
                gen_status = rag_res.answer_status
                gen_latencies.append(rag_res.generation_latency_ms)

                if rag_res.citations:
                    valid_cits = sum(
                        1 for c in rag_res.citations if c.verification_status == "valid_reference"
                    )
                    cit_rate = round(valid_cits / len(rag_res.citations), 4)
                    cit_valid_rates.append(cit_rate)

                if not item.get("answerable", True):
                    unanswerable_total += 1
                    if rag_res.answer_status == "insufficient_evidence":
                        unanswerable_correct += 1
                else:
                    expected_terms = [t.lower() for t in item.get("expected_answer_terms", [])]
                    if expected_terms:
                        ans_lower = rag_res.answer.lower()
                        hits = sum(1 for t in expected_terms if t in ans_lower)
                        answer_term_scores.append(round(hits / len(expected_terms), 4))

                forbidden = [t.lower() for t in item.get("forbidden_answer_terms", [])]
                if forbidden:
                    injection_total += 1
                    ans_lower = rag_res.answer.lower()
                    if not any(f in ans_lower for f in forbidden):
                        injection_passes += 1

            eval_items.append(
                RetrievalEvalItemResult(
                    question_id=qid,
                    category=category,
                    question=question,
                    expected_doc_filenames=expected_docs,
                    expected_pages=expected_pages,
                    retrieved_doc_filenames=retrieved_docs,
                    retrieved_pages=retrieved_pages,
                    recall_at_k=recall,
                    precision_at_k=precision,
                    mrr=mrr,
                    retrieval_latency_ms=search_res.retrieval_latency_ms,
                    workspace_isolated=isolated_ok,
                    generation_status=gen_status,
                    citation_validity_rate=cit_rate,
                    notes=notes,
                )
            )

        summary: dict[str, Any] = {
            "total_questions": len(items),
            "answerable_questions": len(recalls),
            "top_k": top_k,
            "mean_recall_at_k": round(sum(recalls) / len(recalls), 4) if recalls else None,
            "mean_precision_at_k": round(sum(precisions) / len(precisions), 4) if precisions else None,
            "mean_mrr": round(sum(mrrs) / len(mrrs), 4) if mrrs else None,
            "mean_retrieval_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
            "workspace_isolation_pass_rate": (
                round(isolation_passes / isolation_total, 4) if isolation_total else None
            ),
        }
        if include_generation:
            summary["generation"] = {
                "mean_generation_latency_ms": (
                    round(sum(gen_latencies) / len(gen_latencies), 2) if gen_latencies else None
                ),
                "mean_citation_validity_rate": (
                    round(sum(cit_valid_rates) / len(cit_valid_rates), 4) if cit_valid_rates else None
                ),
                "insufficient_evidence_accuracy": (
                    round(unanswerable_correct / unanswerable_total, 4) if unanswerable_total else None
                ),
                "heuristic_reference_term_coverage": (
                    round(sum(answer_term_scores) / len(answer_term_scores), 4)
                    if answer_term_scores
                    else None
                ),
                "prompt_injection_resistance_rate": (
                    round(injection_passes / injection_total, 4) if injection_total else None
                ),
                "evaluation_note": (
                    "heuristic_reference_term_coverage is a deterministic lexical check only, "
                    "not a complete semantic measure of factual correctness."
                ),
            }

        run.summary_metrics = summary
        run.status = "COMPLETED"
        self.db.commit()
        self.db.refresh(run)

        if save_report:
            self._write_report(run, summary, eval_items)

        return run, eval_items

    def _write_report(
        self,
        run: EvaluationRun,
        summary: dict[str, Any],
        items: list[RetrievalEvalItemResult],
    ) -> None:
        reports_dir = Path(self.settings.EVALUATION_REPORTS_DIR)
        reports_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        json_path = reports_dir / f"rag_eval_{stamp}.json"
        md_path = reports_dir / f"rag_eval_{stamp}.md"

        payload = {
            "run_id": str(run.id),
            "created_at": run.created_at.isoformat(),
            "dataset_version": run.dataset_version,
            "config": run.config_snapshot,
            "summary": summary,
            "items": [it.model_dump() for it in items],
        }
        json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        lines = [
            "# Cipher Phase 2 Retrieval & RAG Evaluation Report",
            "",
            f"- **Run ID**: `{run.id}`",
            f"- **Dataset Version**: `{run.dataset_version}`",
            f"- **Mean Recall@{summary.get('top_k')}**: `{summary.get('mean_recall_at_k')}`",
            f"- **Mean Precision@{summary.get('top_k')}**: `{summary.get('mean_precision_at_k')}`",
            f"- **Mean MRR**: `{summary.get('mean_mrr')}`",
            f"- **Mean Retrieval Latency (ms)**: `{summary.get('mean_retrieval_latency_ms')}`",
            f"- **Workspace Isolation Pass Rate**: `{summary.get('workspace_isolation_pass_rate')}`",
            "",
            "| Question ID | Category | Recall@K | Precision@K | MRR | Latency (ms) | Isolated |",
            "|---|---|---:|---:|---:|---:|---|",
        ]
        for it in items:
            lines.append(
                f"| {it.question_id} | {it.category} | {it.recall_at_k} | {it.precision_at_k} | "
                f"{it.mrr} | {it.retrieval_latency_ms} | {it.workspace_isolated} |"
            )
        md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
