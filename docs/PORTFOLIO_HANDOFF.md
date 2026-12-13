# Cipher — Portfolio & Resume Handoff Reference

> Repository showcase summary and tailored technical bullet points for **Cipher** (independent portfolio project inspired by pharmaceutical document intelligence workflows). All metrics below come directly from verified Phase 1–5 runs.

## Concise Positioning

- **One-Liner**: Full-stack, zero-cost regulatory document intelligence platform pairing conditional OCR and deterministic compliance triage with hybrid pgvector/FTS + cross-encoder RAG and claim-level citation verification.
- **Stack**: Next.js 15, TypeScript, Tailwind CSS, PDF.js, FastAPI, SQLAlchemy 2.0, PostgreSQL 16 + `pgvector` (HNSW + weighted GIN FTS), LlamaIndex, `BAAI/bge-small-en-v1.5`, `BAAI/bge-reranker-base`, Tesseract, PaddleOCR, EasyOCR, Docker Compose, GitHub Actions.

## Verified Metrics & Honest Limitations

- **Corpus Scale**: 105 seeded synthetic documents, 1,553 indexed chunks, 166 held-out retrieval questions (140 answerable / 20 unanswerable / 6 workspace isolation), 105 labeled compliance cases.
- **Retrieval (`phase5-heldout-v1`)**: `hybrid_rerank` achieved **1.000 Recall@5**, **0.9964 MRR**, and **0.9901 nDCG@5** (vs. `vector`-only **0.5750 Recall@5**, **0.4366 MRR**). Experimental `adaptive` mode maintained **1.000 Recall@5** and **0.9774 MRR** at **27.5% lower mean latency** (`2922.88 ms` vs `4032.60 ms`).
- **Live LLM & Security**: Live Gemini probes (`gemini-3.5-flash-lite`, 8 queries) verified **100% citation correctness**, **93.75% deterministic fact match**, and **0% secret/injection leakage** across 12 adversarial tests (`100%` pass rate).
- **Document Intelligence**: **92.38%** classification accuracy (`97/105`), **100%** digital PyMuPDF accuracy, sequential OCR benchmark comparing Tesseract (`278.34 MB` RSS), PaddleOCR (`4.15 GB` RSS), and EasyOCR.
- **Honest Trade-Offs**: Rule-level compliance F1 is `0.6154` (precision `0.50`, recall `0.80`, doc-level F1 `0.7529`) due to conservative ambiguity checks; CPU cross-encoder reranking introduces ~`4.0 s` latency; MockLLM ablation shows `20%` static refusal accuracy without semantic model reasoning.

## Tailored Resume Bullet Sets

### 1. AI Engineer Focus
- Engineered a zero-cost hybrid RAG engine in FastAPI, LlamaIndex, and PostgreSQL/pgvector fusing dense `bge-small-en-v1.5` cosine search and weighted GIN FTS via Reciprocal Rank Fusion (`k=60`), improving held-out Recall@5 from `0.575` (vector-only) to `1.000` (`0.9964` MRR) across 1,553 indexed chunks.
- Integrated CPU cross-encoder reranking (`bge-reranker-base`) with an experimental score-margin adaptive router cutting mean query latency by `27.5%` (`4.03 s → 2.92 s`) while preserving `1.000` Recall@5, alongside claim-level citation validation and single-pass bounded correction achieving `100%` citation validity in live Gemini evaluation.
- Built a reproducible 5-suite evaluation harness benchmarking exact vs. HNSW (`ef_search`) indexing, CPU threading (`2.82x` isolated speedup), sequential OCR CER/WER (`Tesseract` vs `PaddleOCR` vs `EasyOCR`), and adversarial prompt-injection defenses (`12/12` pass).

### 2. Applied AI Software Engineer Focus
- Architected an end-to-end document intelligence modular monolith (`FastAPI`, `Next.js 15`, `PostgreSQL 16`) with a bounded background job worker that deduplicates PDFs by SHA-256, routes scanned pages dynamically to OCR, extracts segment-provenant metadata, and executes deterministic compliance checks.
- Implemented full retrieval pipeline observability tracking per-stage latencies, ranking shifts (`vector → keyword → RRF → rerank`), context exclusions, and interactive PDF.js page-jump citations across dual `Core` (Docker) and static `Live` (Vercel CDN export) build targets.

### 3. General Software Engineer Focus
- Built a full-stack enterprise workbench with Argon2id password hashing, HttpOnly server-managed sessions, double-submit CSRF tokens, database-enforced workspace RBAC (`Owner / Analyst / Viewer`), audit event logging, and bounded workspace-scoped LRU+TTL caching (verified `0` cross-tenant leaks, `5.1×` cached speedup).
- Automated multi-mode CI/CD checks (Ruff, Pytest, TypeScript strict, ESLint, Next.js standalone + static export builds, Playwright end-to-end specs) and diagnosed container runtime memory constraints (`4.15 GiB` peak OCR RSS vs `512 MB` free PaaS limits) to deliver a sanitized public showcase at `$0` hosting cost.

### 4. Data Engineer Focus
- Designed a unified PostgreSQL 16 + `pgvector` schema (`21` Alembic-managed tables, `vector(384)`, `HNSW`, weighted `tsvector` GIN index) unifying metadata, page-level OCR telemetry, deterministic 480-token document segments/chunks, and retrieval trace lineage without duplicate vector stores.
- Built a deterministic synthetic corpus & sanitization ETL (`105` multi-page PDFs, `1,553` chunks, reproducible evaluation baselines, and allowlist-validated JSON/PDF fixture exports) enabling zero-PII public demonstrations and regression-safe benchmarking.
