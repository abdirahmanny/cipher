# Evaluation

Reproducible benchmark datasets, scripts, and generated reports for Cipher:

- `datasets/phase2_rag_eval.json` — 22-question Phase 2 retrieval & RAG evaluation dataset covering direct factual, metadata, compliance, multi-chunk, conflicting information, unanswerable, wrong-workspace isolation, and prompt-injection cases.
- `reports/` — Generated JSON and Markdown evaluation outputs (gitignored; produced by `scripts/run_ocr_benchmark.py`, `scripts/run_rag_evaluation.py`, and API evaluation endpoints).
