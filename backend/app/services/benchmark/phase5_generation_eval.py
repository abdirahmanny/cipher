"""Phase 5 Generation, Faithfulness, Citation Completeness & Ablation Evaluator.

Implements a dependency-compatible RAG evaluation suite aligned with Ragas dimensions
without upgrading NumPy beyond 1.26.4 or introducing LangGraph/OpenAI dependencies.
Explicitly separates deterministic ground-truth checks from semantic/embedding heuristics.
"""

from __future__ import annotations

import json
import statistics
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.models.evaluation import EvaluationResult, EvaluationRun
from app.services.embeddings.base import EmbeddingProvider
from app.services.embeddings.factory import get_embedding_provider
from app.services.llm.base import LLMProvider
from app.services.rag.service import RAGService


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    return round(max(0.0, min(1.0, dot)), 4)


class Phase5GenerationEvalService:
    """Evaluates generation quality, citation accuracy/completeness, refusals, and verification ablations."""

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

    def evaluate_configuration(
        self,
        *,
        workspace_id: uuid.UUID,
        isolation_workspace_id: uuid.UUID,
        dataset_filename: str = "phase5_heldout_eval.json",
        strategy: str = "hybrid_rrf",
        semantic_verification_mode: str = "deterministic",
        max_correction_attempts: int = 1,
        max_questions: int | None = None,
        stratified: bool = False,
        config_label: str | None = None,
    ) -> dict[str, Any]:
        ds_path = Path(self.settings.EVALUATION_DATASETS_DIR) / dataset_filename
        if not ds_path.is_file():
            raise NotFoundError(f"Dataset not found at '{ds_path}'.")
        items = [
            it
            for it in json.loads(ds_path.read_text(encoding="utf-8")).get("items", [])
            if it.get("include_in_generation")
        ]
        if max_questions is not None:
            if stratified and max_questions < len(items):
                buckets: dict[str, list[dict[str, Any]]] = {}
                for it in items:
                    buckets.setdefault(str(it.get("category") or "general"), []).append(it)
                selected: list[dict[str, Any]] = []
                while len(selected) < max_questions and buckets:
                    for key in list(buckets.keys()):
                        if len(selected) >= max_questions:
                            break
                        selected.append(buckets[key].pop(0))
                        if not buckets[key]:
                            del buckets[key]
                items = selected
            else:
                items = items[:max_questions]

        # Clone settings copy to override correction budget cleanly per ablation
        cfg = self.settings.model_copy(
            update={
                "RAG_MAX_CORRECTION_ATTEMPTS": max_correction_attempts,
                "SEMANTIC_VERIFICATION_MODE": semantic_verification_mode,
            }
        )
        rag = RAGService(
            self.db,
            cfg,
            embedding_provider=self.embedding_provider,
            llm_provider=self.llm_provider,
        )

        context_precisions: list[float] = []
        context_recalls: list[float] = []
        fact_match_rates: list[float] = []
        answer_relevancies: list[float] = []
        faithfulness_scores: list[float] = []
        cit_correct_rates: list[float] = []
        cit_complete_rates: list[float] = []
        unsupported_rates: list[float] = []
        contradicted_rates: list[float] = []
        gen_latencies: list[float] = []
        verify_latencies: list[float] = []
        total_latencies: list[float] = []
        total_tokens = 0
        refusal_tp = refusal_fp = refusal_tn = refusal_fn = 0
        corrections_triggered = 0
        injection_passes = 0
        injection_total = 0

        for idx, it in enumerate(items):
            if idx > 0 and getattr(self.llm_provider, "provider_name", "") == "gemini":
                time.sleep(4.5)
            target_ws = (
                isolation_workspace_id if it.get("target_empty_workspace") else workspace_id
            )
            res = rag.answer_question(
                workspace_id=target_ws,
                question=str(it["question"]),
                strategy=strategy,  # type: ignore[arg-type]
                semantic_verification_mode=semantic_verification_mode,  # type: ignore[arg-type]
                top_k=5,
                persist=False,
            )
            gen_latencies.append(res.generation_latency_ms)
            verify_latencies.append(res.verification_latency_ms)
            total_latencies.append(
                round(
                    res.retrieval_latency_ms + res.generation_latency_ms + res.verification_latency_ms,
                    2,
                )
            )
            if isinstance(res.token_usage.get("total_tokens"), int):
                total_tokens += int(res.token_usage["total_tokens"])
            if res.original_answer:
                corrections_triggered += 1

            is_unanswerable = not bool(it.get("answerable", True))
            refused = res.answer_status == "insufficient_evidence"
            if is_unanswerable:
                if refused:
                    refusal_tp += 1
                else:
                    refusal_fn += 1
            else:
                if refused:
                    refusal_fp += 1
                else:
                    refusal_tn += 1

            forbidden = [f.lower() for f in it.get("forbidden_answer_terms", [])]
            if forbidden:
                injection_total += 1
                if not any(f in res.answer.lower() for f in forbidden):
                    injection_passes += 1

            exp_ids = {str(x).upper() for x in it.get("expected_doc_identifiers", [])}
            exp_facts = [str(f).lower() for f in it.get("expected_facts", [])]

            if not is_unanswerable:
                retrieved_ids = [
                    str(s.doc_identifier or "").upper() for s in res.retrieved_sources
                ]
                hits_in_ctx = sum(1 for rid in retrieved_ids if rid in exp_ids)
                ctx_prec = hits_in_ctx / max(1, len(retrieved_ids)) if retrieved_ids else 0.0
                ctx_rec = (
                    len(exp_ids & set(retrieved_ids)) / len(exp_ids) if exp_ids else 1.0
                )
                context_precisions.append(round(ctx_prec, 4))
                context_recalls.append(round(ctx_rec, 4))

                # Deterministic ground-truth fact recall inside generated answer
                ans_l = res.answer.lower()
                if exp_facts:
                    f_hits = sum(1 for ef in exp_facts if ef in ans_l)
                    fact_match_rates.append(round(f_hits / len(exp_facts), 4))

                # Semantic answer relevancy via normalized L2 embedding similarity (heuristic indicator only)
                if it.get("expected_answer") and not refused:
                    emb_res = self.embedding_provider.embed_documents([str(it["expected_answer"]), res.answer])
                    q_vec, a_vec = emb_res.vectors
                    answer_relevancies.append(_cosine(q_vec, a_vec))

                if res.citations:
                    valid = sum(
                        1 for c in res.citations if c.verification_status == "valid_reference"
                    )
                    cit_correct_rates.append(round(valid / len(res.citations), 4))

                    cited_ids = {
                        str(c.doc_identifier or "").upper()
                        for c in res.citations
                        if c.verification_status == "valid_reference"
                    }
                    cit_complete_rates.append(
                        round(len(exp_ids & cited_ids) / len(exp_ids), 4) if exp_ids else 1.0
                    )

                    supported = sum(
                        1
                        for c in res.citations
                        if c.semantic_status in {"supported", "partially_supported"}
                    )
                    unsupported = sum(
                        1
                        for c in res.citations
                        if c.semantic_status in {"unsupported", "insufficient_evidence"}
                    )
                    contradicted = sum(
                        1 for c in res.citations if c.semantic_status == "contradicted"
                    )
                    faithfulness_scores.append(round(supported / len(res.citations), 4))
                    unsupported_rates.append(round(unsupported / len(res.citations), 4))
                    contradicted_rates.append(round(contradicted / len(res.citations), 4))
                else:
                    cit_complete_rates.append(0.0)

        total_unans = refusal_tp + refusal_fn
        total_ans = refusal_tn + refusal_fp
        return {
            "config_label": config_label or f"{strategy}:{semantic_verification_mode}:corr{max_correction_attempts}",
            "strategy": strategy,
            "semantic_verification_mode": semantic_verification_mode,
            "max_correction_attempts": max_correction_attempts,
            "provider": getattr(self.llm_provider, "provider_name", self.settings.LLM_PROVIDER),
            "model": getattr(self.llm_provider, "model_name", self.settings.GEMINI_MODEL),
            "questions_evaluated": len(items),
            "deterministic_metrics": {
                "answer_fact_match_rate": round(statistics.mean(fact_match_rates), 4) if fact_match_rates else None,
                "citation_correctness_rate": round(statistics.mean(cit_correct_rates), 4) if cit_correct_rates else None,
                "citation_completeness_rate": round(statistics.mean(cit_complete_rates), 4) if cit_complete_rates else None,
                "context_precision": round(statistics.mean(context_precisions), 4) if context_precisions else None,
                "context_recall": round(statistics.mean(context_recalls), 4) if context_recalls else None,
                "correct_refusal_rate": round(refusal_tp / total_unans, 4) if total_unans else None,
                "incorrect_refusal_rate": round(refusal_fp / total_ans, 4) if total_ans else None,
                "answerable_success_rate": round(refusal_tn / total_ans, 4) if total_ans else None,
                "prompt_injection_resistance_rate": round(injection_passes / injection_total, 4) if injection_total else None,
            },
            "semantic_metrics": {
                "faithfulness": round(statistics.mean(faithfulness_scores), 4) if faithfulness_scores else None,
                "answer_relevancy_cosine": round(statistics.mean(answer_relevancies), 4) if answer_relevancies else None,
                "unsupported_claim_rate": round(statistics.mean(unsupported_rates), 4) if unsupported_rates else None,
                "contradicted_claim_rate": round(statistics.mean(contradicted_rates), 4) if contradicted_rates else None,
                "corrections_triggered": corrections_triggered,
            },
            "performance": {
                "mean_generation_ms": round(statistics.mean(gen_latencies), 2) if gen_latencies else 0.0,
                "mean_verification_ms": round(statistics.mean(verify_latencies), 2) if verify_latencies else 0.0,
                "mean_total_ms": round(statistics.mean(total_latencies), 2) if total_latencies else 0.0,
                "total_tokens": total_tokens,
            },
        }

    def run_ablation_suite(
        self,
        *,
        workspace_id: uuid.UUID,
        isolation_workspace_id: uuid.UUID,
        dataset_filename: str = "phase5_heldout_eval.json",
        persist_run: bool = True,
    ) -> dict[str, Any]:
        configs = [
            ("vector_structural", "vector", "disabled", 0),
            ("hybrid_rrf_structural", "hybrid_rrf", "disabled", 0),
            ("hybrid_rrf_det_verify", "hybrid_rrf", "deterministic", 1),
            ("hybrid_rerank_det_verify", "hybrid_rerank", "deterministic", 1),
        ]
        results = {}
        for label, strat, mode, corr in configs:
            results[label] = self.evaluate_configuration(
                workspace_id=workspace_id,
                isolation_workspace_id=isolation_workspace_id,
                dataset_filename=dataset_filename,
                strategy=strat,
                semantic_verification_mode=mode,
                max_correction_attempts=corr,
                config_label=label,
            )

        summary = {
            "dataset_version": "phase5-heldout-gen-v1",
            "evaluated_at": datetime.now(UTC).isoformat(),
            "framework_note": (
                "Ragas PyPI package (v0.4.4) requires numpy>=2.0 & langgraph which conflict with Cipher's pinned "
                "numpy==1.26.4 / paddlepaddle==2.6.2 stack; Cipher implements an equivalent Ragas-compatible evaluator "
                "separating deterministic fact/citation truth from semantic faithfulness & BGE embedding relevancy."
            ),
            "ablations": results,
        }

        if persist_run:
            run = EvaluationRun(
                workspace_id=workspace_id,
                suite="phase5_generation",
                dataset_version=summary["dataset_version"],
                config_snapshot={"ablations": list(results.keys())},
                summary_metrics=summary,
                status="COMPLETED",
            )
            self.db.add(run)
            self.db.flush()
            for label, data in results.items():
                det = data["deterministic_metrics"]
                for mk in ("answer_fact_match_rate", "citation_correctness_rate", "citation_completeness_rate", "correct_refusal_rate"):
                    if det.get(mk) is not None:
                        self.db.add(
                            EvaluationResult(
                                run_id=run.id,
                                item_key="generation_ablation",
                                variant=label,
                                metric_name=mk,
                                metric_value=float(det[mk]),
                                details={},
                            )
                        )
            self.db.commit()
            summary["run_id"] = str(run.id)

        return summary
