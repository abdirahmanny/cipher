# ROADMAP.md — Cipher Development Roadmap

Development proceeds **strictly one phase at a time**. Each phase requires passing tests, verification checks, and explicit user approval before moving to the next phase.

---

## Phase 0 — Initialization and Architecture *(Completed)*

- **Deliverables**:
  - Environment & dependency compatibility verification
  - Zero-cost & free-tier feasibility assessment
  - Foundational docs: `AGENTS.md`, `ARCHITECTURE.md`, `ROADMAP.md`, `DESIGN.md`, `README.md`
  - `.gitignore`, `.env.example`, minimal directory skeleton
  - Initial Git repository and Phase 0 commit
- **Acceptance Criteria**:
  - All foundational docs are consistent with the approved stack and $0 constraint.
  - No heavyweight model weights or paid cloud resources are provisioned.
  - Clean Git status with descriptive initial commit.

---

## Phase 1 — Document Intelligence Pipeline *(Completed)*

- **Dependencies**: Phase 0 approved; Python 3.11 environment (Docker) with Tesseract binary and PostgreSQL 16 + `pgvector`.
- **Deliverables**:
  - FastAPI modular monolith foundation, SQLAlchemy 2.0 Phase 1 schema, Alembic migration (`0001_phase1_initial`), bounded background worker (`BoundedJobWorker`) with startup interrupted-job recovery, and REST API endpoints (`/health`, `/workspaces`, `/documents`, `/jobs`, `/compliance`, `/benchmarks/ocr`).
  - Ingestion service: PDF validation, SHA-256 workspace-scoped duplicate detection, UUID-keyed private storage.
  - Extraction & OCR routing: PyMuPDF digital text check, `pdfplumber` table/layout extraction, selective OpenCV preprocessing, interchangeable adapters for Tesseract, PaddleOCR, and EasyOCR, plus reproducible subprocess-isolated OCR benchmarking (CER, WER, latency, failure rate).
  - Document splitting & classification: boundary detection for bundled PDFs + deterministic rule-based classifier across target document categories with ambiguity review flagging.
  - Metadata extraction: deterministic regex + Pydantic-validated extraction with page-level source evidence and conflict detection (no fabricated fields).
  - Compliance rule engine: configurable deterministic rules (expiration, 3–4 year age demo policy, missing fields, date inconsistency, invalid/ambiguous dates, conflicting metadata/IDs, review flagging).
  - Synthetic sample PDFs + OCR ground-truth dataset (`sample_documents/`) and 21-test Pytest suite verified against PostgreSQL 16.
- **Acceptance Criteria**:
  - Sample single and bundled PDFs split, classify, extract metadata, and emit deterministic compliance findings with page-level evidence. *(Met)*
  - All 3 OCR adapters pass unit/interface checks and execute end-to-end in the reproducible OCR benchmark. *(Met)*
  - `pytest` (21/21) and `ruff check` pass with zero failures. *(Met)*

---

## Phase 2 — Core RAG *(Completed)*

- **Dependencies**: Phase 1 approved; PostgreSQL 16 + `pgvector` running locally via Docker Compose.
- **Deliverables**:
  - Alembic migration `0002_phase2_rag` adding indexing status columns on `documents`, canonical `document_chunks` (`vector(384)` + GIN `search_tsv`), `conversations`, `messages`, and `citations`.
  - Segment-aware token chunking via LlamaIndex `SentenceSplitter` (`480` tokens, `64` overlap) preserving document/segment/page/metadata provenance and SHA-256 content hashes.
  - Local Hugging Face `BAAI/bge-small-en-v1.5` (384-dim CPU) `EmbeddingProvider` + `CipherLlamaIndexEmbedding` with singleton caching and persistent `huggingface_cache` volume.
  - Exact cosine vector similarity retrieval scoped by `workspace_id` + `CipherLlamaIndexRetriever`.
  - `LLMProvider` abstraction with `GeminiProvider` (`google-genai`), `OllamaProvider` (local HTTP), and `MockLLMProvider` (tests-only).
  - Evidence-grounded QA (`RAGService`) with `<UNTRUSTED_SOURCE>` prompt hardening, context token budgets, insufficient-evidence handling, and structural citation validation.
  - 22-question evaluation dataset (`evaluation/datasets/phase2_rag_eval.json`) and 34-test Pytest suite verified against PostgreSQL 16 + `pgvector`.
- **Acceptance Criteria**:
  - End-to-end ingestion-to-query flow persists chunks/embeddings in `pgvector` and returns answers with DB-resolved page citations. *(Met)*
  - Switching between Gemini and Ollama requires only configuration changes; unconfigured LLM returns explicit `503`. *(Met)*
  - Tests verify workspace isolation, citation integrity, prompt-injection hardening, and Pydantic validation (34/34 passing). *(Met)*

---

## Phase 3 — Advanced RAG & Retrieval Benchmarking *(Completed)*

- **Dependencies**: Phase 2 approved.
- **Implemented Deliverables**:
  - Weighted PostgreSQL Full-Text Search (`search_tsv` weighted `'simple'` for structured identifiers/revisions + `'english'` for body/metadata, `GIN` index) with parameterized exact/normalized hyphenated-identifier boosting.
  - Modular retrieval strategies over canonical `document_chunks`: `keyword`, `vector` (Phase 2 baseline preserved), `metadata_filtered` (explicit + deterministic query-analyzed filters), `hybrid_rrf` (Reciprocal Rank Fusion `k=60`), and `hybrid_rerank` (CPU `BAAI/bge-reranker-base`, 15 candidates -> top 5, `batch_size=4`, explicit fallback to `hybrid_rrf`).
  - Enhanced `ContextSelector` (token-budget enforcement, same-document near-duplicate suppression preserving conflicts across distinct documents, controlled adjacent-chunk expansion, exclusion tracing).
  - Claim-level `CitationVerifier` separating structural provenance checks from deterministic numeric/date/identifier consistency checks and bounded LLM semantic entailment (`supported`, `partially_supported`, `unsupported`, `contradicted`, `insufficient_evidence`, `verification_unavailable`), plus single-pass bounded correction (`RAG_MAX_CORRECTION_ATTEMPTS=1`).
  - Persisted `RetrievalTrace` observability (`retrieval_traces` table via Alembic `0003_phase3_advanced_rag`) and REST endpoints (`/api/v1/rag/traces`, `/api/v1/evaluations/comparative`).
  - 54-question challenging benchmark (`evaluation/datasets/phase3_rag_eval.json`) across 15 synthetic PDFs, comparative 5-strategy benchmark, ablation studies, failure analysis, and budgeted 12-question live Gemini evaluation (`gemini-3.5-flash-lite`).
- **Acceptance Criteria**:
  - Comparative benchmark executes reproducibly across all 5 strategies without fabricated metrics (`hybrid_rerank`: MRR `0.9896`, nDCG@5 `0.9906`, Recall@1 `0.8455` vs `vector` baseline MRR `0.8983`, Recall@1 `0.6997`). *(Met)*
  - Citation verifier catches fabricated chunk IDs, cross-workspace chunks, numeric/date contradictions, and unsupported claims (45/45 tests passing against PostgreSQL 16 + `pgvector`). *(Met)*

---

## Phase 4 — Full-Stack Application *(Complete)*

- **Dependencies**: Phase 3 approved.
- **Deliverables (Implemented)**:
  - **Local Authentication & Session Security**: Argon2id password hashing, opaque server-managed HttpOnly `cipher_session` cookies (SHA-256 hashed tokens in `auth_sessions`), `cipher_csrf` double-submit CSRF validation (`X-CSRF-Token`), sliding-window login rate limiting, restricted CORS, and session listing/revocation.
  - **Workspace Membership, RBAC & Audit Logging**: Centralized permission matrix (`Owner`, `Analyst`, `Viewer`) enforced server-side via `WorkspaceContext` across every router (`workspaces`, `documents`, `jobs`, `compliance`, `rag`, `benchmarks`, `evaluations`), last-owner guard, protected PDF streaming (`GET /documents/{id}/file`), single-use expiring invitations, Alembic migration `0004_phase4_auth_rbac_audit`, and persistent sanitized `audit_events`.
  - **Next.js App Router Platform (`frontend/`)**: Strict TypeScript dark-slate enterprise UI implementing `/login`, `/register`, Overview (`/`), Document Library (`/documents`), Split-Pane PDF.js Inspector (`/documents/[id]`), Intelligence Workspace (`/intelligence`) with Citation Verification & Retrieval Pipeline Inspector, Compliance Center (`/compliance`), AI Evaluation Lab (`/evaluation`), and Workspace Settings & Audit Governance (`/settings`).
  - **Docker & Idempotent Demo Seeding**: Containerized `cipher_frontend` service in `docker-compose.yml` + `scripts/seed_phase4_demo.py` provisioning isolated synthetic `cipher-demo` workspace and `Owner`/`Analyst`/`Viewer` development accounts.
  - **Security, Unit & E2E Testing**: Backend RBAC/CSRF/session/populated cross-workspace isolation tests, Vitest frontend unit tests, and Playwright E2E suite verifying all 14 core workflows end-to-end.
- **Acceptance Criteria**:
  - Users can authenticate, upload a bundled/synthetic PDF, inspect split segments and compliance findings, approve/reject a finding, query the workspace, click a citation to jump to the exact page in the PDF viewer, and inspect retrieval traces and benchmark evaluations. *(Met)*
  - Viewer restrictions and cross-workspace unauthorized access across populated workspaces are blocked server-side and verified via automated integration & E2E tests. *(Met)*

---

## Phase 5 — Reliability, Optimization, Observability & Advanced AI Evaluation *(Completed)*

- **Dependencies**: Phase 4 approved.
- **Deliverables (Implemented)**:
  - **Expanded 105-Doc / 1,553-Chunk Corpus & Ground-Truth Datasets**: Deterministic synthetic regulatory corpus ingested into `phase5-eval-ws`, with `50`-Q dev tuning split, `166`-Q held-out retrieval split, `48`-Q generation evaluation, `105`-case compliance evaluation, `30`-case OCR/DI evaluation, and `16`-case adversarial prompt injection suite (`evaluation/datasets/phase5_*.json`).
  - **Database, Caching & CPU Optimizations**: Alembic `0005_phase5_hnsw_and_indexes` (pgvector HNSW `m=16, ef_construction=64` + expression index + `EXPLAIN ANALYZE`), `CPU_TORCH_THREADS=4` cross-encoder speedup, experimental `adaptive` retrieval routing, and workspace-isolated bounded LRU+TTL cache (`app/core/cache.py`).
  - **Worker, Provider, Security & Observability Hardening**: Worker retry backoff, stale `RUNNING` reconciliation, mid-flight deletion guards; fail-fast auth handling & jittered retry on Gemini/Ollama providers; PDF max-page cap & active `/JavaScript`/`/JS`/`/Launch` rejection; `/health/ready`, HTTP timing middleware, and Owner/Analyst `/api/v1/observability/metrics` (JSON & Prometheus).
  - **5-Tab Evaluation Dashboard & Split E2E / CI**: Upgraded `/evaluation` frontend UI (`Retrieval`, `Generation`, `Document Intelligence`, `Compliance`, `System Performance`), `.github/workflows/ci.yml`, `EVALUATION.md`, `PERFORMANCE.md`, and `SECURITY.md`.
- **Acceptance Criteria**:
  - Offline & paced live Gemini evaluations, controlled `1/5/10` concurrency load tests, `54` backend Pytest tests, `4` Vitest tests, and `3` split Playwright E2E specs pass with reproducible persisted metrics. *(Met)*

---

## Phase 6 — Deployment, Public Demonstration, Documentation & Portfolio Readiness *(Completed — Repo Ready; Manual Vercel Launch & Recording Pending)*

- **Dependencies**: Phase 5 approved.
- **Deliverables (Implemented)**:
  - **Dual-Mode Frontend Architecture (`Cipher Core` + `Cipher Live`)**: Built zero-backend `NEXT_PUBLIC_APP_MODE=live` showcase inside the existing Next.js 15 App Router frontend (`/demo`, `/demo/documents`, `/demo/intelligence`, `/demo/compliance`, `/demo/evaluation`, `/demo/architecture`, `/demo/walkthrough`), reusing PDF.js, Citation Evidence Panel, Retrieval Trace Panel, and Recharts without exposing login/settings/DB controls.
  - **Reproducible Public Data Sanitization & Export Pipeline**: `scripts/export_public_demo.py` (`FIXTURE_VERSION=cipher-public-demo-v1`) exports 9 synthetic PDFs (~101 KB), 7 real Gemini RAG QA responses, 5-strategy retrieval traces, and Phase 5 benchmarks into `evaluation/public_demo/` and `frontend/public/demo-{data,pdfs}/`, scrubbing private fields and validating allowlists/SHA-256 hashes.
  - **Zero-Cost Hosting & Deployment Config**: Assessed Render, Railway, Fly.io, and Vercel Hobby against measured Docker RSS (`1.154 GiB` backend, `4.15 GiB` PaddleOCR peak), selecting Vercel Hobby (`frontend/vercel.json`, `frontend/.env.example`) for Cipher Live while keeping Cipher Core intact locally.
  - **Recording Guide, Architecture Diagrams & Portfolio Readiness**: Added `docs/architecture.md`, `docs/VIDEO_WALKTHROUGH_GUIDE.md`, `docs/PORTFOLIO_HANDOFF.md`, `docs/screenshots/`, polished `README.md`, extended `.github/workflows/ci.yml` to verify both Core and Live Next.js builds, and added Pytest (`tests/test_phase6_public_export.py`), Vitest (`public-demo.test.tsx`), and Playwright (`e2e/public-demo.spec.ts`) verification.
- **Acceptance Criteria**:
  - Standalone `NEXT_PUBLIC_APP_MODE=live` production server serves all 7 showcase routes with PDF.js rendering, citation-to-page navigation, trace exploration, and zero backend dependencies (`$0` Vercel Hobby ready). *(Met)*
  - Cipher Core local Docker stack, personalized demo accounts, persisted volumes, and Phase 1–5 tests pass without regression. *(Met)*
  - Manual user actions remaining outside automation: connecting the Vercel Hobby project dashboard (`frontend/` root directory, `NEXT_PUBLIC_APP_MODE=live`) and recording/linking the 2–3 minute video via `NEXT_PUBLIC_WALKTHROUGH_VIDEO_URL`. *(Documented)*
