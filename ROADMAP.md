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

## Phase 4 — Full-Stack Application *(Next — Awaiting Approval)*

- **Dependencies**: Phase 3 approved; detailed visual design approved before UI styling.
- **Deliverables**:
  - FastAPI REST API endpoints: auth & RBAC, workspaces, documents, search/chat, compliance review, evaluation summaries, jobs, health checks.
  - Next.js (TypeScript + Tailwind + `shadcn/ui`) application implementing:
    - Overview Dashboard
    - Document Library (upload, search, metadata, PDF preview)
    - Intelligence Workspace (filters, chat, page-level citation navigation via `pdfjs-dist`)
    - Compliance Center (rules, findings, human approval/rejection/correction)
    - Processing Monitor (stage status, errors, retries)
    - AI Evaluation Lab (baseline views wired to real evaluation outputs)
  - API & frontend integration tests.
- **Acceptance Criteria**:
  - Users can upload a bundled PDF, inspect split segments and compliance findings, approve/reject a finding, query the workspace, and click a citation to jump to the exact page in the PDF viewer.
  - Cross-workspace unauthorized access is blocked and covered by integration tests.

---

## Phase 5 — Reliability, Observability & Full AI Evaluation

- **Dependencies**: Phase 4 approved.
- **Deliverables**:
  - Persistent local background processing worker with bounded concurrency, startup recovery for interrupted jobs, bounded retries, and idempotent ingestion guards.
  - Structured JSON logging with latency and token tracking.
  - Complete quantitative evaluation suites in `evaluation/`:
    - OCR Benchmark (Tesseract vs. PaddleOCR vs. EasyOCR: CER, WER, metadata accuracy, latency, failure rate).
    - Retrieval Benchmark (4 strategies).
    - Generation Evaluation (Ragas configured strictly with local/free-tier providers + deterministic citation checks).
    - Compliance Evaluation (Precision, Recall, F1, FP/FN on synthetic ground-truth documents).
  - AI Evaluation Lab frontend visualizations (Recharts) consuming persisted `evaluation_runs` / `evaluation_results`.
- **Acceptance Criteria**:
  - All 4 evaluation pipelines execute end-to-end and persist results to PostgreSQL + `evaluation/reports/`.
  - Interrupted job recovery and retry limits are verified via tests.

---

## Phase 6 — Deployment & Portfolio Readiness

- **Dependencies**: Phase 5 approved.
- **Deliverables**:
  - Production-grade `docker-compose.yml` running Postgres+pgvector, FastAPI backend, and Next.js frontend cleanly at $0.
  - GitHub Actions CI workflow (linting, type-checking, unit/integration tests within free minutes).
  - Synthetic pharmaceutical/regulatory demonstration dataset (`sample_documents/`).
  - Security review checklist, architecture diagrams, published reproducible benchmark reports, and interview-ready documentation.
  - Zero-cost deployment feasibility verification (local Docker Compose + optional Vercel frontend / demo recording if public backend hosting exceeds free-tier RAM/CPU).
- **Acceptance Criteria**:
  - Clean `docker compose up --build` reproduces the entire platform locally from scratch.
  - CI passes on GitHub Actions free tier with zero paid services or secrets committed.
