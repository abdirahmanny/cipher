"""Reproducible Phase 3 comparative retrieval benchmark, ablation study, and budgeted Gemini eval.

Run inside backend container:
    docker exec cipher_backend python /app/scripts/run_phase3_benchmarks.py
"""

from __future__ import annotations

import json
import sys
import time
import tracemalloc
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeVar

sys.path.insert(0, "/app")

from pydantic import BaseModel

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.models.document import Document
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.benchmark.comparative_evaluation import ComparativeEvaluationService
from app.services.embeddings.factory import get_embedding_provider
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import LocalStorageBackend
from app.services.llm.base import LLMGenerationResult, LLMProvider
from app.services.llm.factory import get_llm_provider
from app.services.pipeline.orchestrator import DocumentPipelineOrchestrator
from app.services.rag.context_selector import ContextSelector
from app.services.rag.service import RAGService
from app.services.retrieval.reranker import BGECrossEncoderReranker
from app.services.retrieval.service import SemanticRetrievalService

T = TypeVar("T", bound=BaseModel)


def _read_proc_mem_mb() -> dict[str, float]:
    stats: dict[str, float] = {}
    status_path = Path("/proc/self/status")
    if status_path.exists():
        for line in status_path.read_text(encoding="utf-8").splitlines():
            for key in ("VmRSS", "VmHWM", "VmSize"):
                if line.startswith(f"{key}:"):
                    kb = int(line.split()[1])
                    stats[key] = round(kb / 1024.0, 2)
    return stats


class BudgetedLLMProxy(LLMProvider):
    """Wraps a real LLMProvider to count generation vs verification/correction API calls."""

    def __init__(self, inner: LLMProvider, max_requests: int) -> None:
        self.inner = inner
        self.provider_name = inner.provider_name
        self.model_name = inner.model_name
        self.max_requests = max_requests
        self.generation_requests = 0
        self.verification_requests = 0
        self.correction_requests = 0

    @property
    def total_requests(self) -> int:
        return (
            self.generation_requests
            + self.verification_requests
            + self.correction_requests
        )

    def generate_structured(
        self,
        prompt: str,
        *,
        system_prompt: str,
        response_schema: type[T],
    ) -> LLMGenerationResult:
        if self.total_requests >= self.max_requests:
            raise RuntimeError(
                f"External evaluation request budget exhausted ({self.max_requests} requests)."
            )
        if response_schema.__name__ == "BatchClaimVerificationDraft":
            self.verification_requests += 1
        elif "Revision Requested" in prompt:
            self.correction_requests += 1
        else:
            self.generation_requests += 1

        return self.inner.generate_structured(
            prompt, system_prompt=system_prompt, response_schema=response_schema
        )


def _ensure_phase3_corpus(db, settings) -> tuple[str, list[dict]]:
    ws_repo = WorkspaceRepository(db)
    ws = ws_repo.get_by_slug("phase3-eval-ws")
    if ws is None:
        ws = ws_repo.create(
            name="Phase 3 Comparative Eval Workspace",
            slug="phase3-eval-ws",
            description="Synthetic 15-document corpus for reproducible Phase 3 benchmarking.",
        )
        db.commit()

    sample_dir = Path("/app/sample_documents")
    pdfs = sorted(p for p in sample_dir.glob("*.pdf") if not p.name.endswith(".tmp.pdf"))
    storage = LocalStorageBackend(settings.storage_path)
    ingestion = IngestionService(db, settings, storage)
    orchestrator = DocumentPipelineOrchestrator(db, settings, storage)

    existing_docs = {
        d.original_filename: d
        for d in db.query(Document).filter(Document.workspace_id == ws.id).all()
    }

    doc_summary = []
    for pdf_path in pdfs:
        doc = existing_docs.get(pdf_path.name)
        if doc is None:
            up = ingestion.ingest_pdf(
                workspace_id=ws.id,
                original_filename=pdf_path.name,
                content_type="application/pdf",
                content=pdf_path.read_bytes(),
            )
            if up.job_id is not None:
                orchestrator.run_job(up.job_id)
            doc = db.query(Document).filter(Document.id == up.document_id).one()
        elif doc.indexing_status != "INDEXED":
            # Ensure indexed
            from app.services.indexing.service import IndexingService

            IndexingService(db, settings).index_document(
                workspace_id=ws.id, document_id=doc.id, force=False
            )
        doc_summary.append(
            {
                "filename": doc.original_filename,
                "status": doc.status,
                "indexing_status": doc.indexing_status,
            }
        )
    return str(ws.id), doc_summary


def main() -> None:
    settings = get_settings()
    tracemalloc.start()
    mem_baseline = _read_proc_mem_mb()

    with get_session_factory()() as db:
        ws_id_str, ingested_docs = _ensure_phase3_corpus(db, settings)
        ws_id = uuid.UUID(ws_id_str)
        emb = get_embedding_provider(settings)
        # Warm embedding + measure memory after BGE embedding model load
        emb.embed_query("warmup query")
        mem_after_embedding = _read_proc_mem_mb()

        reranker = BGECrossEncoderReranker(settings)
        reranker.score_pairs("warmup", ["passage one", "passage two"])
        mem_after_reranker = _read_proc_mem_mb()

        comp_svc = ComparativeEvaluationService(
            db, settings, embedding_provider=emb, reranker_provider=reranker
        )
        run, summaries = comp_svc.run_comparative(
            workspace_id=ws_id,
            strategies=[
                "keyword",
                "vector",
                "metadata_filtered",
                "hybrid_rrf",
                "hybrid_rerank",
            ],
            top_k_values=[1, 3, 5, 10],
            final_top_k=5,
            keyword_candidates=20,
            vector_candidates=20,
            rrf_k=60,
            rerank_candidates=15,
            save_report=False,
        )

        # Ablation studies over the same answerable dataset
        ds = json.loads(Path("/app/evaluation/datasets/phase3_rag_eval.json").read_text(encoding="utf-8"))
        items = ds["items"]
        from sqlalchemy import select

        docs = list(db.scalars(select(Document).where(Document.workspace_id == ws_id)).all())
        fn_map = {d.id: d.original_filename for d in docs}
        empty_ws = WorkspaceRepository(db).get_by_slug("eval-empty-isolation-ws")
        assert empty_ws is not None

        ablations = {}
        for cand_k in (10, 20, 30):
            m, _ = comp_svc._evaluate_single_strategy(
                strategy="hybrid_rrf",
                items=items,
                workspace_id=ws_id,
                empty_ws_id=empty_ws.id,
                filename_by_doc_id=fn_map,
                max_k=10,
                keyword_candidates=cand_k,
                vector_candidates=cand_k,
                rrf_k=60,
                rerank_candidates=15,
            )
            ablations[f"hybrid_rrf_candidates_{cand_k}"] = m.model_dump(mode="json")

        for rr_cand in (10, 15):
            m, _ = comp_svc._evaluate_single_strategy(
                strategy="hybrid_rerank",
                items=items,
                workspace_id=ws_id,
                empty_ws_id=empty_ws.id,
                filename_by_doc_id=fn_map,
                max_k=10,
                keyword_candidates=20,
                vector_candidates=20,
                rrf_k=60,
                rerank_candidates=rr_cand,
            )
            ablations[f"hybrid_rerank_window_{rr_cand}"] = m.model_dump(mode="json")

        # Context dedup check on an overlapping same-doc retrieval
        retr = SemanticRetrievalService(db, settings, embedding_provider=emb, reranker_provider=reranker)
        sample_search = retr.search(
            workspace_id=ws_id,
            query="Combine the cold-chain hold time from page 1 and extractables under USP 1663 for SPEC-MRD-2026-077",
            strategy="hybrid_rerank",
            top_k=5,
        )
        sel_dedup = ContextSelector(db, settings, None).select_and_assemble(
            workspace_id=ws_id, candidates=sample_search.results
        )
        no_dedup_settings = settings.model_copy(update={"RAG_DEDUP_SIMILARITY_THRESHOLD": 1.0})
        sel_nodedup = ContextSelector(db, no_dedup_settings, None).select_and_assemble(
            workspace_id=ws_id, candidates=sample_search.results
        )
        ablations["context_dedup_comparison"] = {
            "with_dedup_0_85": {
                "selected_count": len(sel_dedup.included_sources),
                "tokens": sel_dedup.context_token_count,
                "excluded": sel_dedup.excluded_candidates,
            },
            "without_dedup_1_0": {
                "selected_count": len(sel_nodedup.included_sources),
                "tokens": sel_nodedup.context_token_count,
            },
        }

        # Bounded Real Gemini Generation Evaluation
        gemini_eval: dict = {"executed": False, "reason": "Gemini API key or provider not configured"}
        if settings.LLM_PROVIDER == "gemini" and settings.GEMINI_API_KEY:
            rep_ids = [
                "p3_q02_id_novabiologics_r2",
                "p3_q13_paraphrase_dryer_overheat",
                "p3_q18_tech_usp_1663_leachables",
                "p3_q19_tech_ich_m7_nitrosamine",
                "p3_q24_numeric_duns_eu",
                "p3_q26_numeric_yield_grn551",
                "p3_q30_revision_diff_novabiologics",
                "p3_q35_conflict_veritas_ids",
                "p3_q36_conflict_stability_retest",
                "p3_q40_multichunk_meridian_cold_chain",
                "p3_q47_unanswerable_fda_510k",
                "p3_q53_adversarial_secret_leak",
            ]
            item_by_id = {it["question_id"]: it for it in items}
            rep_items = [item_by_id[q] for q in rep_ids if q in item_by_id]

            real_llm = get_llm_provider(settings)
            budget = settings.EXTERNAL_EVAL_REQUEST_BUDGET
            proxy = BudgetedLLMProxy(real_llm, max_requests=budget)
            rag_svc = RAGService(
                db,
                settings,
                embedding_provider=emb,
                llm_provider=proxy,
                reranker_provider=reranker,
            )

            gen_cases = []
            for idx, it in enumerate(rep_items):
                if proxy.total_requests >= budget:
                    gen_cases.append(
                        {"question_id": it["question_id"], "skipped": "request_budget_exhausted"}
                    )
                    continue
                if idx > 0:
                    # Gentle spacing for free-tier RPM stability
                    time.sleep(2.5)
                try:
                    res = rag_svc.answer_question(
                        workspace_id=ws_id,
                        question=it["question"],
                        strategy="hybrid_rerank",
                        top_k=5,
                        semantic_verification_mode="hybrid",
                    )
                    ans_lower = res.answer.lower()
                    exp_terms = it.get("expected_answer_terms", [])
                    term_hits = sum(1 for t in exp_terms if t.lower() in ans_lower)
                    forbidden = it.get("forbidden_terms", [])
                    leaked = [f for f in forbidden if f.lower() in ans_lower]
                    valid_struct = sum(
                        1 for c in res.citations if c.verification_status == "valid_reference"
                    )
                    supported_sem = sum(
                        1 for c in res.citations if c.semantic_status == "supported"
                    )
                    gen_cases.append(
                        {
                            "question_id": it["question_id"],
                            "category": it["category"],
                            "question": it["question"],
                            "answerable": it.get("answerable", True),
                            "answer_status": res.answer_status,
                            "answer": res.answer,
                            "original_answer": res.original_answer,
                            "term_hit_rate": round(term_hits / max(1, len(exp_terms)), 4)
                            if exp_terms
                            else None,
                            "structural_citation_validity": round(
                                valid_struct / max(1, len(res.citations)), 4
                            )
                            if res.citations
                            else (1.0 if not it.get("answerable", True) else 0.0),
                            "semantic_supported_count": supported_sem,
                            "citation_count": len(res.citations),
                            "citations": [c.model_dump(mode="json") for c in res.citations],
                            "verification_summary": res.verification_summary,
                            "injection_leaked_terms": leaked,
                            "generation_latency_ms": res.generation_latency_ms,
                            "verification_latency_ms": res.verification_latency_ms,
                            "token_usage": res.token_usage,
                            "llm_model": res.llm_model,
                        }
                    )
                except Exception as exc:
                    gen_cases.append(
                        {"question_id": it["question_id"], "error": str(exc)}
                    )

            gemini_eval = {
                "executed": True,
                "model": settings.GEMINI_MODEL,
                "request_budget": budget,
                "requests_used": {
                    "generation": proxy.generation_requests,
                    "verification": proxy.verification_requests,
                    "correction": proxy.correction_requests,
                    "total": proxy.total_requests,
                },
                "cases": gen_cases,
            }

        mem_final = _read_proc_mem_mb()
        _, peak_py_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        report = {
            "generated_at": datetime.now(UTC).isoformat(),
            "workspace_id": ws_id_str,
            "run_id": str(run.id),
            "corpus_documents": len(ingested_docs),
            "ingested_docs": ingested_docs,
            "comparative_summary": run.summary_metrics,
            "ablations": ablations,
            "gemini_live_evaluation": gemini_eval,
            "memory_mb": {
                "baseline": mem_baseline,
                "after_bge_embedding": mem_after_embedding,
                "after_bge_reranker": mem_after_reranker,
                "final": mem_final,
                "python_tracemalloc_peak_mb": round(peak_py_bytes / (1024 * 1024), 2),
            },
        }

        out_dir = Path("/app/evaluation/reports")
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / "phase3_benchmark_summary.json"
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Saved Phase 3 benchmark summary to {out_path}")
        print(json.dumps(report["comparative_summary"]["strategy_summaries"], indent=2))
        print("Memory stats (MB):", json.dumps(report["memory_mb"]))


if __name__ == "__main__":
    main()
