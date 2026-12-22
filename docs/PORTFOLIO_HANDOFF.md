# Cipher — Portfolio & Resume Handoff Reference

> Concise summary and resume bullet points for **Cipher** (independent portfolio project inspired by pharmaceutical regulatory document workflows). All metrics below reflect verified reproducible evaluation runs.

## One-Liner & Stack

- **Summary:** Zero-cost regulatory document intelligence platform pairing conditional OCR and deterministic compliance triage with hybrid `pgvector`/FTS + cross-encoder RAG and claim-level citation verification.
- **Stack:** Next.js 15, TypeScript, Tailwind CSS, PDF.js, FastAPI, SQLAlchemy 2.0, PostgreSQL 16 + `pgvector` (HNSW + weighted GIN FTS), LlamaIndex, `BAAI/bge-small-en-v1.5`, `BAAI/bge-reranker-base`, Tesseract, PaddleOCR, EasyOCR, Docker Compose, GitHub Actions.

## Key Verified Numbers

- **Corpus Scale:** `105` synthetic documents, `1,553` indexed chunks, `166` held-out retrieval questions (`140` answerable, `20` unanswerable, `6` cross-workspace isolation), `105` labeled compliance cases.
- **Retrieval (`phase5-heldout-v1`):** `hybrid_rerank` reached **`1.0000` Recall@5**, **`0.9964` MRR**, and **`0.9916` nDCG@5** (`3,307.65 ms` mean latency vs `vector`-only `0.5750` R@5, `0.4366` MRR). `adaptive` routing held **`1.0000` Recall@5** and **`0.9726` MRR** at **`1,949.06 ms`** mean latency (`41%` faster than full reranking).
- **Live Gemini & Security (`gemini-3.5-flash-lite`):** Across `20` stratified held-out questions (`adaptive`), Cipher recorded **`100%` citation correctness**, **`100%` faithfulness**, **`0.9062` citation completeness**, **`0.9688` context recall**, **`0.75` answerable success / `0.75` refusal accuracy**, and **`100%` prompt-injection resistance** (`16/16` offline, `5/5` live adversarial, `0` secret leaks).
- **Document Intelligence & Compliance:** **`100%` (`105/105`)** classification accuracy across 10 document categories; deterministic compliance rules achieved **Precision `0.9302` / Recall `1.0000` / F1 `0.9639`** (`TP=40, FP=3, FN=0`, document-level F1 `0.9756`); sequential OCR benchmarked Tesseract (`280.1 MiB` RSS, `893 ms`), PaddleOCR (`4,212.3 MiB` RSS), and EasyOCR.

## Resume Bullet Points

### AI / ML Engineer
- Built a zero-cost hybrid RAG system (`FastAPI`, `LlamaIndex`, PostgreSQL/`pgvector`) combining `BAAI/bge-small-en-v1.5` cosine search and weighted GIN full-text search via Reciprocal Rank Fusion (`k=60`) and exact-ID boosting, raising held-out Recall@5 from `0.575` (`vector`) to **`1.000`** (`0.9964` MRR with `bge-reranker-base`) over `1,553` chunks.
- Designed identifier-aware `adaptive` reranking and evidence-gated abstention cutting held-out mean latency by `41%` (`3.31 s → 1.95 s`) at `0.9726` MRR, plus claim-level citation verification reaching **`100%` citation correctness** and `100%` faithfulness on stratified live `gemini-3.5-flash-lite` evaluations.
- Engineered an automated evaluation harness benchmarking exact vs HNSW (`ef_search`) indexing, CPU PyTorch threading (`3.14x` isolated pass speedup), sequential OCR CER/WER (`Tesseract` vs `PaddleOCR` vs `EasyOCR`), and adversarial prompt-injection defenses (`16/16` pass).

### Full-Stack / Backend Engineer
- Architected a modular monolith (`FastAPI`, `Next.js 15`, PostgreSQL 16) with SHA-256 PDF deduplication, active-action (`/JavaScript`/`/Launch`) upload guards, bounded async job recovery, `100%` document classification across 10 categories, and deterministic compliance rules (`0.9639` F1 across `105` cases).
- Implemented Argon2id authentication, `HttpOnly` server sessions, double-submit CSRF tokens, server-side workspace RBAC (`Owner / Analyst / Viewer`), audit logging, and workspace-isolated LRU+TTL caching (`0.0%` error rate across concurrent load tests; `0` cross-tenant leaks).
- Diagnosed container RAM ceilings (`4.21 GiB` peak OCR RSS vs `512 MB` free PaaS caps) and built a sanitized static-fixture export pipeline (`Cipher Live`) delivering PDF.js page-jump citations and retrieval traces on Vercel Hobby for `$0`.
