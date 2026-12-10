# Evaluation

Reproducible benchmark datasets, scripts, and generated reports for Cipher:

- `datasets/phase2_rag_eval.json` — Preserved 22-question Phase 2 baseline evaluation dataset (direct factual, metadata, compliance, multi-chunk, conflicting info, unanswerable, workspace isolation, prompt injection).
- `datasets/phase3_rag_eval.json` — Expanded 54-question Phase 3 comparative benchmark dataset over 15 synthetic pharmaceutical/regulatory PDFs (adding distractor revisions, normalized/hyphenated IDs, technical terminology, multi-doc synthesis, conflicting stability/metadata, unanswerable, isolation, and adversarial injection cases).
- `reports/phase3_benchmark_summary.json` — Measured Phase 3 comparative results (`keyword`, `vector`, `metadata_filtered`, `hybrid_rrf`, `hybrid_rerank`), ablation studies, peak RSS memory measurements, and 12-question live `gemini-3.5-flash-lite` generation evaluation.
- Transient report runs (`ocr_benchmark_*`, `rag_eval_*`, `phase3_comparative_*`) are gitignored and produced by `scripts/run_ocr_benchmark.py`, `scripts/run_rag_evaluation.py`, `scripts/run_phase3_benchmarks.py`, and API evaluation endpoints.

## Reproduction Commands

```bash
# Phase 2 Baseline (22 questions, vector baseline)
docker compose exec backend python /app/scripts/run_rag_evaluation.py

# Phase 3 Comparative Benchmark + Ablations + Bounded Gemini Eval
docker compose exec backend python /app/scripts/run_phase3_benchmarks.py
```
