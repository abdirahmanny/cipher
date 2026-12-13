# Evaluation

Reproducible benchmark datasets, scripts, and generated reports for Cipher:

- `datasets/phase2_rag_eval.json` — Preserved 22-question Phase 2 baseline evaluation dataset (direct factual, metadata, compliance, multi-chunk, conflicting info, unanswerable, workspace isolation, prompt injection).
- `datasets/phase3_rag_eval.json` — Expanded 54-question Phase 3 comparative benchmark dataset over 15 synthetic pharmaceutical/regulatory PDFs (adding distractor revisions, normalized/hyphenated IDs, technical terminology, multi-doc synthesis, conflicting stability/metadata, unanswerable, isolation, and adversarial injection cases).
- `reports/phase3_benchmark_summary.json` — Measured Phase 3 comparative results (`keyword`, `vector`, `metadata_filtered`, `hybrid_rrf`, `hybrid_rerank`), ablation studies, peak RSS memory measurements, and 12-question live `gemini-3.5-flash-lite` generation evaluation.
- `datasets/phase5_dev_eval.json`, `phase5_heldout_eval.json`, `phase5_compliance_eval.json`, `phase5_ocr_di_eval.json`, `phase5_adversarial_eval.json` — Expanded Phase 5 benchmark datasets spanning 105 synthetic documents and 1,553 indexed chunks (`phase5-eval-ws`).
- `reports/phase5_benchmark_summary.json`, `phase5_live_gemini_eval.json`, `phase5_load_test.json` — Phase 5 offline, paced live Gemini, HNSW vs Exact, compliance P/R/F1, OCR/DI, adversarial, cache, and concurrency load-test reports.
- Transient report runs (`ocr_benchmark_*`, `rag_eval_*`, `phase3_comparative_*`, `phase5_*.tmp.*`) are gitignored and produced by benchmark scripts and API evaluation endpoints.

## Reproduction Commands

```bash
# Phase 2 Baseline (22 questions, vector baseline)
docker compose exec backend python /app/scripts/run_rag_evaluation.py

# Phase 3 Comparative Benchmark + Ablations + Bounded Gemini Eval
docker compose exec backend python /app/scripts/run_phase3_benchmarks.py

# Phase 5 105-Doc Corpus + Full Offline/Live Evaluations + Load Test
docker compose exec backend python /app/scripts/generate_phase5_corpus.py
docker compose exec backend python /app/scripts/ingest_phase5_corpus.py
docker compose exec backend python -u /app/scripts/run_phase5_evaluations.py --mode offline --resume
docker compose exec backend python -u /app/scripts/run_phase5_evaluations.py --mode live --live-budget 8
docker compose exec backend python -u /app/scripts/run_load_test.py
```
