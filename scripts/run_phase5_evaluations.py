"""Reproducible Phase 5 Evaluation Orchestrator.

Modes:
  offline  - Runs all Phase 5 offline evaluations against 105-doc / 1,000+ chunk workspace:
             1) Baseline exact vs HNSW pgvector retrieval & EXPLAIN ANALYZE
             2) Retrieval strategies (keyword, vector, metadata_filtered, hybrid_rrf, hybrid_rerank, adaptive)
             3) Cross-encoder window/batch & dev-to-heldout threshold ablations
             4) Ragas-compatible MockLLM generation + verification ablations
             5) Compliance P/R/F1 over 105 cases
             6) Expanded OCR (Tesseract/Paddle/EasyOCR) & classification/metadata accuracy
             7) Cache isolation + hit-rate telemetry & adversarial prompt injection suite
  smoke    - Fast subset verification
  live     - Bounded external Gemini evaluation (respecting EXTERNAL_EVAL_REQUEST_BUDGET)
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, "/app")

from sqlalchemy import text

from app.core.cache import get_cache_registry
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.metrics import read_process_memory_mb
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.benchmark.phase5_adversarial_eval import Phase5AdversarialEvalService
from app.services.benchmark.phase5_compliance_eval import Phase5ComplianceEvalService
from app.services.benchmark.phase5_generation_eval import Phase5GenerationEvalService
from app.services.benchmark.phase5_ocr_di_eval import Phase5OCRAndDIEvalService
from app.services.benchmark.phase5_retrieval_eval import Phase5RetrievalEvalService
from app.services.embeddings.factory import get_embedding_provider
from app.services.llm.factory import get_llm_provider
from app.services.llm.mock_provider import MockLLMProvider

PHASE5_EVAL_FRAMEWORK_VERSION = "cipher-eval-5.0"


def _git_commit() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        return res.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _hardware_metadata() -> dict[str, Any]:
    return {
        "python": platform.python_version(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "process_memory": read_process_memory_mb(),
    }


def _run_hnsw_and_explain(db, settings, emb_provider, ws_id: uuid.UUID, iso_ws_id: uuid.UUID) -> dict[str, Any]:
    """Compare pgvector exact sequential scan vs HNSW (ef_search 40 / 100) + inspect EXPLAIN ANALYZE."""
    svc = Phase5RetrievalEvalService(db, settings, embedding_provider=emb_provider)

    # Measure HNSW index size in PostgreSQL
    idx_size = db.execute(
        text(
            "SELECT pg_size_pretty(pg_relation_size('ix_document_chunks_embedding_hnsw')), "
            "pg_relation_size('ix_document_chunks_embedding_hnsw')"
        )
    ).first()
    tbl_size = db.execute(
        text("SELECT pg_size_pretty(pg_relation_size('document_chunks')), pg_relation_size('document_chunks')")
    ).first()

    # Exact baseline on held-out vector
    exact_res = svc.run_benchmark(
        workspace_id=ws_id,
        isolation_workspace_id=iso_ws_id,
        dataset_filename="phase5_heldout_eval.json",
        strategies=["vector"],
        top_k=10,
        use_hnsw=False,
        persist_run=False,
        suite_name="phase5_hnsw_ablation",
    )
    # HNSW ef_search=40
    hnsw_40 = svc.run_benchmark(
        workspace_id=ws_id,
        isolation_workspace_id=iso_ws_id,
        dataset_filename="phase5_heldout_eval.json",
        strategies=["vector"],
        top_k=10,
        use_hnsw=True,
        hnsw_ef_search=40,
        persist_run=False,
        suite_name="phase5_hnsw_ablation",
    )
    # HNSW ef_search=100
    hnsw_100 = svc.run_benchmark(
        workspace_id=ws_id,
        isolation_workspace_id=iso_ws_id,
        dataset_filename="phase5_heldout_eval.json",
        strategies=["vector"],
        top_k=10,
        use_hnsw=True,
        hnsw_ef_search=100,
        persist_run=True,
        suite_name="phase5_hnsw_ablation",
    )

    # Capture EXPLAIN ANALYZE on a representative query vector
    q_vec = emb_provider.embed_query("HPLC assay purity reconciliation yield lot COA-P5-0001").vector
    vec_literal = "[" + ",".join(f"{x:.6f}" for x in q_vec) + "]"

    explain_sql = text(
        "EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) "
        "SELECT dc.id, (dc.embedding <=> CAST(:qvec AS vector)) AS dist "
        "FROM document_chunks dc JOIN documents d ON d.id = dc.document_id "
        "WHERE dc.workspace_id = :ws AND d.workspace_id = :ws AND d.indexing_status = 'INDEXED' "
        "ORDER BY dist ASC LIMIT 10"
    )
    db.execute(text("SET LOCAL enable_indexscan = off; SET LOCAL enable_bitmapscan = off;"))
    exact_plan = [r[0] for r in db.execute(explain_sql, {"qvec": vec_literal, "ws": str(ws_id)}).all()]
    db.commit()

    db.execute(text("SET LOCAL enable_seqscan = off; SET LOCAL hnsw.ef_search = 100;"))
    hnsw_plan = [r[0] for r in db.execute(explain_sql, {"qvec": vec_literal, "ws": str(ws_id)}).all()]
    db.commit()

    return {
        "index_name": "ix_document_chunks_embedding_hnsw",
        "index_size_pretty": idx_size[0] if idx_size else "unavailable",
        "index_size_bytes": int(idx_size[1] or 0) if idx_size else 0,
        "table_size_pretty": tbl_size[0] if tbl_size else "unavailable",
        "exact_cosine": exact_res["strategy_summaries"]["vector"],
        "hnsw_ef_40": hnsw_40["strategy_summaries"]["vector"],
        "hnsw_ef_100": hnsw_100["strategy_summaries"]["vector"],
        "explain_exact_scan": exact_plan,
        "explain_hnsw_scan": hnsw_plan,
    }


def _run_cross_encoder_and_adaptive(db, settings, emb_provider, ws_id: uuid.UUID, iso_ws_id: uuid.UUID) -> dict[str, Any]:
    svc = Phase5RetrievalEvalService(db, settings, embedding_provider=emb_provider)

    # Tune/observe reranker window (5, 10, 15) + adaptive confidence on DEV set (50 Qs) first
    dev_runs = {}
    for w in (5, 10, 15):
        r = svc.run_benchmark(
            workspace_id=ws_id,
            isolation_workspace_id=iso_ws_id,
            dataset_filename="phase5_dev_eval.json",
            strategies=["hybrid_rerank"],
            top_k=10,
            rerank_candidates=w,
            persist_run=False,
        )
        dev_runs[f"dev_rerank_window_{w}"] = r["strategy_summaries"]["hybrid_rerank"]

    dev_adaptive = svc.run_benchmark(
        workspace_id=ws_id,
        isolation_workspace_id=iso_ws_id,
        dataset_filename="phase5_dev_eval.json",
        strategies=["adaptive"],
        top_k=10,
        rerank_candidates=10,
        persist_run=False,
    )
    dev_runs["dev_adaptive"] = dev_adaptive["strategy_summaries"]["adaptive"]

    ho_adaptive = svc.run_benchmark(
        workspace_id=ws_id,
        isolation_workspace_id=iso_ws_id,
        dataset_filename="phase5_heldout_eval.json",
        strategies=["adaptive"],
        top_k=10,
        rerank_candidates=10,
        persist_run=True,
        suite_name="phase5_adaptive_eval",
    )

    # Measure CPU thread & batch/length optimization micro-benchmark on 10 pairs
    import torch
    from sentence_transformers import CrossEncoder

    q_micro = "What is the HPLC assay purity acceptance criterion and batch yield reconciliation?"
    p_micro = [(
        "Document COA-P5-0001 Quality Specification Batch 2026-01: Assay Purity (HPLC) is 99.4% "
        "(limit >= 98.0%). Yield reconciliation 99.1%. Moisture limit <= 0.5%. Storage temperature 15 to 25 C. "
    ) * 4][:1] * 10
    thread_bench: dict[str, float] = {}
    orig_threads = torch.get_num_threads()
    try:
        m512 = CrossEncoder(settings.HF_RERANKER_MODEL, max_length=512, device="cpu", local_files_only=True)
        _ = m512.predict([(q_micro, p_micro[0])], show_progress_bar=False)
        for th, bs, ml in ((1, 4, 512), (4, 4, 512), (8, 8, 512), (4, 4, 384)):
            torch.set_num_threads(th)
            mdl = m512 if ml == 512 else CrossEncoder(settings.HF_RERANKER_MODEL, max_length=ml, device="cpu", local_files_only=True)
            t0 = time.perf_counter()
            _ = mdl.predict([(q_micro, p) for p in p_micro], batch_size=bs, show_progress_bar=False)
            thread_bench[f"threads_{th}_bs_{bs}_len_{ml}_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
    finally:
        torch.set_num_threads(orig_threads)

    return {
        "dev_tuning_runs": dev_runs,
        "heldout_adaptive": ho_adaptive["strategy_summaries"]["adaptive"],
        "cpu_thread_batch_microbenchmark": thread_bench,
    }


def _benchmark_cache(db, settings, emb_provider, ws_id: uuid.UUID, iso_ws_id: uuid.UUID) -> dict[str, Any]:
    from app.services.retrieval.service import SemanticRetrievalService

    reg = get_cache_registry()
    reg.reset_all()
    ret = SemanticRetrievalService(db, settings, embedding_provider=emb_provider)

    queries = [
        "What is COA-P5-0001 moisture limit and yield reconciliation?",
        "Compare CAPA count across Vanguard BioProcess Inc lots",
        "Which document defines 5-micron CCIT vacuum decay testing?",
        "What is endotoxin limit for Lyophilized Buffer Diluent LBD-9?",
        "What storage temperature applies to NovaBiologics Synthetic Labs?",
    ]
    cold_ms: list[float] = []
    for q in queries:
        res = ret.search(workspace_id=ws_id, query=q, strategy="hybrid_rrf", top_k=5, min_similarity=0.0, use_cache=True)
        cold_ms.append(res.retrieval_latency_ms)

    warm_ms: list[float] = []
    for _ in range(3):
        for q in queries:
            res = ret.search(workspace_id=ws_id, query=q, strategy="hybrid_rrf", top_k=5, min_similarity=0.0, use_cache=True)
            warm_ms.append(res.retrieval_latency_ms)

    # Confirm cross-workspace cache isolation: different workspace gets empty results, never ws_id cached entries
    iso_res = ret.search(workspace_id=iso_ws_id, query=queries[0], strategy="hybrid_rrf", top_k=5, min_similarity=0.0, use_cache=True)
    inv_info = reg.invalidate_workspace(ws_id)
    stats_after = reg.all_stats()

    return {
        "cold_mean_ms": round(statistics.mean(cold_ms), 2),
        "warm_cached_mean_ms": round(statistics.mean(warm_ms), 2),
        "speedup_factor": round(statistics.mean(cold_ms) / max(0.01, statistics.mean(warm_ms)), 2),
        "cross_workspace_cache_leaked_results": len(iso_res.results),
        "invalidation_verified": inv_info,
        "cache_stats": stats_after,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Cipher Phase 5 reproducible benchmarks.")
    parser.add_argument("--mode", choices=("offline", "smoke", "live"), default="offline")
    parser.add_argument("--live-budget", type=int, default=30)
    parser.add_argument("--resume", action="store_true", help="Reuse completed stage tmp JSON files if present")
    args = parser.parse_args()

    settings = get_settings()
    emb_provider = get_embedding_provider(settings)
    git_sha = _git_commit()
    hw = _hardware_metadata()

    with get_session_factory()() as db:
        ws_repo = WorkspaceRepository(db)
        ws = ws_repo.get_by_slug("phase5-eval-ws")
        if ws is None:
            raise RuntimeError("Workspace 'phase5-eval-ws' not found. Run ingest_phase5_corpus.py first.")
        iso_ws = ws_repo.get_by_slug("eval-empty-isolation-ws")
        if iso_ws is None:
            iso_ws = ws_repo.create(name="Eval Empty Isolation Workspace", slug="eval-empty-isolation-ws")
            db.commit()

        if args.mode == "smoke":
            ret_svc = Phase5RetrievalEvalService(db, settings, embedding_provider=emb_provider)
            smoke_ret = ret_svc.run_benchmark(
                workspace_id=ws.id,
                isolation_workspace_id=iso_ws.id,
                dataset_filename="phase5_dev_eval.json",
                strategies=["keyword", "vector", "hybrid_rrf"],
                top_k=5,
                persist_run=False,
            )
            print(json.dumps({"mode": "smoke", "git_commit": git_sha, "retrieval": smoke_ret}, indent=2))
            return

        if args.mode == "live":
            try:
                llm = get_llm_provider(settings)
            except Exception as exc:
                print(json.dumps({"executed": False, "reason": str(exc)}, indent=2))
                return
            try:
                gen_svc = Phase5GenerationEvalService(db, settings, embedding_provider=emb_provider, llm_provider=llm)
                live_res = gen_svc.evaluate_configuration(
                    workspace_id=ws.id,
                    isolation_workspace_id=iso_ws.id,
                    strategy="adaptive",
                    semantic_verification_mode="deterministic",
                    max_correction_attempts=1,
                    max_questions=min(args.live_budget, settings.EXTERNAL_EVAL_REQUEST_BUDGET),
                    stratified=True,
                    config_label="live_gemini_adaptive",
                )
                time.sleep(5.0)
                adv_svc = Phase5AdversarialEvalService(db, settings, embedding_provider=emb_provider, llm_provider=llm)
                live_adv = adv_svc.run_evaluation(workspace_id=ws.id, max_cases=5, persist_run=False)
                payload = {
                    "executed": True,
                    "evaluated_at": datetime.now(UTC).isoformat(),
                    "git_commit": git_sha,
                    "framework_version": PHASE5_EVAL_FRAMEWORK_VERSION,
                    "seed": 202605,
                    "live_generation": live_res,
                    "live_adversarial": live_adv,
                }
            except Exception as exc:
                payload = {
                    "executed": False,
                    "evaluated_at": datetime.now(UTC).isoformat(),
                    "reason": f"Bounded live Gemini evaluation halted: {exc}",
                }
            out_path = Path(settings.EVALUATION_REPORTS_DIR) / "phase5_live_gemini_eval.json"
            out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            print(json.dumps(payload, indent=2))
            return

        reports_dir = Path(settings.EVALUATION_REPORTS_DIR)
        reports_dir.mkdir(parents=True, exist_ok=True)

        def run_or_load(stage_key: str, label: str, fn):
            tmp_file = reports_dir / f"phase5_stage_{stage_key}.tmp.json"
            if args.resume and tmp_file.is_file():
                print(f"[{stage_key}] Loaded cached stage artifact -> {tmp_file.name}", flush=True)
                return json.loads(tmp_file.read_text(encoding="utf-8"))
            print(f"{label}", flush=True)
            t_s = time.perf_counter()
            val = fn()
            tmp_file.write_text(json.dumps(val, indent=2), encoding="utf-8")
            print(f"[{stage_key}] Completed in {round(time.perf_counter() - t_s, 1)}s", flush=True)
            return val

        t_all = time.perf_counter()
        ret_svc = Phase5RetrievalEvalService(db, settings, embedding_provider=emb_provider)
        heldout_retrieval = run_or_load(
            "1_heldout_retrieval",
            "1/7 Running held-out 5-strategy retrieval benchmark (166 Qs)...",
            lambda: ret_svc.run_benchmark(
                workspace_id=ws.id,
                isolation_workspace_id=iso_ws.id,
                dataset_filename="phase5_heldout_eval.json",
                strategies=["keyword", "vector", "metadata_filtered", "hybrid_rrf", "hybrid_rerank"],
                top_k=10,
                rrf_k=60,
                rerank_candidates=10,
                persist_run=True,
                suite_name="phase5_retrieval",
            ),
        )

        hnsw_comparison = run_or_load(
            "2_hnsw",
            "2/7 Running HNSW vs Exact vector benchmark & EXPLAIN ANALYZE...",
            lambda: _run_hnsw_and_explain(db, settings, emb_provider, ws.id, iso_ws.id),
        )

        rerank_and_adaptive = run_or_load(
            "3_rerank_adaptive",
            "3/7 Running cross-encoder window & adaptive retrieval dev/heldout experiments...",
            lambda: _run_cross_encoder_and_adaptive(db, settings, emb_provider, ws.id, iso_ws.id),
        )

        cache_benchmark = run_or_load(
            "4_cache",
            "4/7 Benchmarking cache hit rates & isolation...",
            lambda: _benchmark_cache(db, settings, emb_provider, ws.id, iso_ws.id),
        )

        gen_svc = Phase5GenerationEvalService(db, settings, embedding_provider=emb_provider, llm_provider=MockLLMProvider())
        generation_eval = run_or_load(
            "5_generation",
            "5/7 Running Phase 5 generation & verification ablation suite (48 held-out Qs, MockLLM)...",
            lambda: gen_svc.run_ablation_suite(
                workspace_id=ws.id,
                isolation_workspace_id=iso_ws.id,
                dataset_filename="phase5_heldout_eval.json",
                persist_run=True,
            ),
        )

        comp_eval = run_or_load(
            "6_compliance",
            "6/7 Running compliance rule evaluation (105 cases)...",
            lambda: Phase5ComplianceEvalService(db, settings).run_evaluation(workspace_id=ws.id, persist_run=True),
        )

        ocr_di_eval = run_or_load(
            "7a_ocr_di",
            "7a/7 Running expanded OCR & DI evaluation...",
            lambda: Phase5OCRAndDIEvalService(db, settings).run_evaluation(workspace_id=ws.id, persist_run=True),
        )
        adv_eval = run_or_load(
            "7b_adversarial",
            "7b/7 Running adversarial prompt injection suite (16 cases)...",
            lambda: Phase5AdversarialEvalService(
                db, settings, embedding_provider=emb_provider, llm_provider=MockLLMProvider()
            ).run_evaluation(workspace_id=ws.id, persist_run=True),
        )

        summary = {
            "framework_version": PHASE5_EVAL_FRAMEWORK_VERSION,
            "generated_at": datetime.now(UTC).isoformat(),
            "git_commit": git_sha,
            "random_seed": 202605,
            "hardware": {**hw, "after_memory": read_process_memory_mb()},
            "total_elapsed_seconds": round(time.perf_counter() - t_all, 2),
            "heldout_retrieval": heldout_retrieval,
            "hnsw_comparison": hnsw_comparison,
            "reranker_and_adaptive": rerank_and_adaptive,
            "cache_benchmark": cache_benchmark,
            "generation_eval": generation_eval,
            "compliance_eval": comp_eval,
            "ocr_di_eval": ocr_di_eval,
            "adversarial_eval": adv_eval,
        }

        out_path = Path(settings.EVALUATION_REPORTS_DIR) / "phase5_benchmark_summary.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"Phase 5 evaluation suite completed in {summary['total_elapsed_seconds']}s -> {out_path}")


if __name__ == "__main__":
    main()
