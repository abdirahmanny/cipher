# Cipher — AI Document Intelligence & Compliance Platform

> **Disclaimer**: Cipher is an independent portfolio project inspired by pharmaceutical regulatory document processing, OCR benchmarking, and RAG workflows explored during a Pfizer AI Engineering Externship. It is **not** an official Pfizer product, uses **zero** proprietary or confidential datasets, and makes **no** legally authoritative compliance determinations.

---

## Overview

**Cipher** is a modular-monolith document intelligence, deterministic compliance validation, and evidence-grounded Retrieval-Augmented Generation (RAG) platform designed to operate strictly at **$0 monetary cost**.

### Implemented Capabilities

#### Phase 1 — Document Intelligence Pipeline
- **Multi-Document PDF Ingestion & Deduplication**: Single/multi-PDF upload, extension/MIME/`%PDF-` magic-byte/PyMuPDF structural validation, encrypted/corrupted PDF rejection, SHA-256 workspace-scoped duplicate detection, and UUID-keyed private storage (`LocalStorageBackend`).
- **Intelligent Page-Level Extraction & OCR Routing**: Uses `PyMuPDF` (`fitz`) and `pdfplumber` for digital text, word bounding boxes, and tables; routes scanned, low-text, or garbled-encoding pages to OCR while skipping blank pages.
- **Modular OCR Engine & Reproducible Benchmarking**: Shared `OCREngine` adapter interface for **Tesseract** (default), **PaddleOCR**, and **EasyOCR** with selective OpenCV preprocessing and subprocess-isolated multi-engine benchmarking (CER, WER, latency, failure rate).
- **Bundled PDF Segmentation & Classification**: Explainable boundary detection + deterministic rule-based classification (`supplier_data_form`, `vendor_certificate`, `certificate_of_analysis`, `compliance_form`, `manufacturing_record`, `unknown`) with human review flagging.
- **Structured Metadata & Deterministic Compliance**: Regex/structural metadata extraction with page-level provenance, conflict detection, and configurable compliance rules.

#### Phase 2 — Core RAG Pipeline
- **Segment-Aware Token Chunking**: LlamaIndex `SentenceSplitter` paired with the `BAAI/bge-small-en-v1.5` Hugging Face tokenizer (`CHUNK_SIZE_TOKENS=480`, `CHUNK_OVERLAP_TOKENS=64`) preserving segment boundaries, exact multi-page attribution, metadata snapshots, and deterministic SHA-256 content hashes.
- **Local Embedding Generation**: Singleton CPU `BGEEmbeddingProvider` (`BAAI/bge-small-en-v1.5`, 384-dim, L2-normalized) with `Represent this sentence for searching relevant passages: ` query prefixing, batch encoding (`EMBEDDING_BATCH_SIZE=16`), and persistent Hugging Face volume caching (`huggingface_cache`), wrapped in `CipherLlamaIndexEmbedding` so weights are loaded only once.
- **Canonical PostgreSQL + `pgvector` Storage**: Single `document_chunks` table managed via Alembic (`0002_phase2_rag`, `0003_phase3_advanced_rag`) storing `vector(384)` embeddings, weighted `search_tsv` (`tsvector` + GIN index), chunking/embedding versions, and metadata snapshots—avoiding redundant LlamaIndex `PGVectorStore` tables.
- **Atomic Indexing & Reprocessing**: Separate `indexing_status` tracking on `documents` (`NOT_INDEXED | QUEUED | INDEXING | INDEXED | FAILED`), unchanged-digest skip logic, atomic chunk replacement, failure preservation of previously valid chunks, and interrupted `INDEX` job recovery.
- **LLM Provider Abstraction & Grounded QA**: `LLMProvider` interface with `GeminiProvider` (`google-genai` free tier, timeout + bounded `429`/transient retry), `OllamaProvider` (optional local HTTP), and `MockLLMProvider` (tests-only). Enforces `<UNTRUSTED_SOURCE>` delimiters, token context budgets (`RAG_MAX_CONTEXT_TOKENS=2200`), insufficient-evidence short-circuiting, structural citation validation against retrieved workspace chunks, and PostgreSQL query/citation persistence (`conversations`, `messages`, `citations`).

#### Phase 3 — Advanced RAG & Retrieval Benchmarking
- **PostgreSQL Full-Text Search & Identifier Matching**: Weighted `search_tsv` (`simple` weight A/D for structured document/revision identifiers + `english` weight B/C for metadata/body) with `GIN` index, `websearch_to_tsquery` + `OR` expansion, `ts_rank_cd`, and parameterized normalized hyphenated-ID boosting.
- **Interchangeable Retrieval Strategies**: `keyword`, `vector` (Phase 2 baseline preserved), `metadata_filtered` (explicit date/revision/organization/type/`compliance_status` filters + deterministic query analysis), `hybrid_rrf` (RRF `k=60`, `20+20` candidates), and `hybrid_rerank` (lazy CPU `BAAI/bge-reranker-base`, `15 -> 5` candidates, `batch_size=4`, explicit fallback to `hybrid_rrf`).
- **Enhanced Context Assembly**: Token-budgeted selection (`RAG_MAX_CONTEXT_TOKENS=2200`), same-document near-duplicate suppression (`RAG_DEDUP_SIMILARITY_THRESHOLD=0.90`) preserving cross-document conflicts, controlled adjacent-chunk expansion (`RAG_ADJACENT_CHUNK_WINDOW=1`), and excluded-candidate tracking.
- **Claim-Level Citation Verification & Observability**: Stage 1 structural DB/workspace check + deterministic numeric/date/identifier consistency check + bounded LLM semantic verification (`supported`, `partially_supported`, `unsupported`, `contradicted`, `insufficient_evidence`, `verification_unavailable`), single-pass bounded correction (`RAG_MAX_CORRECTION_ATTEMPTS=1`), and persisted `RetrievalTrace` records (`/api/v1/rag/traces`).
- **Comparative Benchmark & Live Gemini Evaluation**: 15 synthetic distractor/revisioned/conflicting/adversarial PDFs and 54-question benchmark (`evaluation/datasets/phase3_rag_eval.json`) evaluated across all 5 strategies plus a budgeted 12-question live `gemini-3.5-flash-lite` run.

#### Phase 4 — Full-Stack Platform, Auth & RBAC
- **Local Authentication & Session Security**: Argon2id password hashing (`argon2-cffi`), opaque server-managed HttpOnly `cipher_session` cookies (SHA-256 hashed in `auth_sessions`), `cipher_csrf` + `X-CSRF-Token` validation on state-changing requests, sliding-window login rate limiting, restricted CORS, and session listing/revocation.
- **Server-Side Workspace RBAC & Audit Trail**: Centralized `owner` / `analyst` / `viewer` permission matrix (`app/core/permissions.py`) enforced on every API route (`403` on non-member or insufficient role), protected PDF file streaming (`GET /documents/{id}/file`), last-owner protection, single-use expiring local invitations, Alembic `0004_phase4_auth_rbac_audit`, and sanitized `audit_events`.
- **Enterprise Next.js 15 App Router UI (`frontend/`)**: Deep charcoal/slate workbench (`/login`, `/register`, Overview `/`, Document Library `/documents`, `PDF.js` Split-Pane Inspector `/documents/[id]`, Intelligence Workspace `/intelligence` with Citation Evidence & Retrieval Pipeline Inspector, Compliance Center `/compliance`, AI Evaluation Lab `/evaluation`, and Workspace Settings `/settings`).

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Backend (Implemented)** | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, `argon2-cffi`, Pytest, Ruff |
| **Document & OCR (Implemented)** | PyMuPDF (`fitz`), pdfplumber, OpenCV (`opencv-python-headless`), Tesseract, PaddleOCR, EasyOCR |
| **Core & Advanced RAG (Implemented)** | `sentence-transformers` (`BAAI/bge-small-en-v1.5` 384-dim CPU + `BAAI/bge-reranker-base` CPU cross-encoder), `llama-index-core`, `llama-index-embeddings-huggingface`, RRF (`k=60`), `google-genai`, optional Ollama HTTP |
| **Database (Implemented)** | PostgreSQL 16 + `pgvector` + weighted `tsvector` GIN FTS (`auth_sessions`, `workspace_memberships`, `audit_events`, `retrieval_traces`) |
| **Frontend (Implemented)** | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Lucide, Recharts, `pdfjs-dist`, TanStack Query, Zod, Vitest, Playwright |
| **Advanced Eval (Phase 5)** | Ragas (local/free-tier) & full Compliance Precision/Recall/F1 suite |
| **Infrastructure** | Docker, Docker Compose (`postgres`, `backend`, `frontend` + persistent volumes) |

---

## Project Status

- **Phase 0 — Initialization and Architecture**: Complete
- **Phase 1 — Document Intelligence Pipeline**: Complete
- **Phase 2 — Core RAG**: Complete
- **Phase 3 — Advanced RAG & Retrieval Benchmarking**: Complete
- **Phase 4 — Full-Stack Application & RBAC**: Complete
- **Next Phase**: **Phase 5 — Reliability, Observability & Full AI Evaluation** *(awaiting explicit approval)*
- See [ROADMAP.md](./ROADMAP.md), [DESIGN.md](./DESIGN.md), and [ARCHITECTURE.md](./ARCHITECTURE.md) for details.

---

## Quickstart (Docker Compose & Demo Environment)

1. **Copy environment template (optional override for local dev)**:
   ```bash
   cp .env.example .env
   ```
   *(Never commit `.env` or API keys. Only `sample_documents/` synthetic/public files should be used with external free-tier APIs.)*

2. **Build and start PostgreSQL 16 (`pgvector`), FastAPI backend, and Next.js frontend**:
   ```bash
   docker compose up -d --build postgres backend frontend
   ```

3. **Run Alembic database migrations**:
   ```bash
   docker compose exec backend alembic upgrade head
   ```

4. **Seed the isolated development demo workspace & RBAC roles (idempotent, dev-only)**:
   ```bash
   docker compose exec backend python /app/scripts/seed_phase4_demo.py
   ```
   Development-only accounts seeded for `cipher-demo`:
   - **Owner (Minato)**: `owner@cipher.local` / `CipherDevDemo!2026`
   - **Analyst (Light Yagami)**: `analyst@cipher.local` / `CipherDevDemo!2026`
   - **Viewer (Thorfinn)**: `viewer@cipher.local` / `CipherDevDemo!2026`

5. **Open the application**:
   - Web UI: `http://localhost:3000` (proxies `/api/v1/*` same-origin to `cipher_backend`)
   - API Health & OpenAPI Docs: `http://localhost:8000/health` and `http://localhost:8000/docs`

---

## Phase 2 Configuration (Chunking, Embeddings & LLM Providers)

### Chunking & Embedding Defaults
- `CHUNK_SIZE_TOKENS=480`, `CHUNK_OVERLAP_TOKENS=64` (`CHUNKING_VERSION=llama_sentence_480_64_v1`): Keeps every chunk safely within `BAAI/bge-small-en-v1.5`'s 512-token ceiling (accounting for `[CLS]`/`[SEP]` tokens) while preserving sentence and paragraph boundaries and never crossing `DocumentSegment` boundaries.
- `HF_EMBEDDING_MODEL=BAAI/bge-small-en-v1.5`, `HF_EMBEDDING_DIM=384`, `HF_DEVICE=cpu`, `EMBEDDING_BATCH_SIZE=16`.
- Weights cache inside the persistent Docker volume `huggingface_cache` (`/root/.cache/huggingface`).

### LLM Provider Setup (Zero-Cost Options)
- **Default Unconfigured Behavior**: If `LLM_PROVIDER` is unset or `GEMINI_API_KEY` is empty, **semantic search (`/api/v1/rag/search`) remains fully operational**, while `/api/v1/rag/query` returns an explicit HTTP `503` (`provider_not_configured`) rather than silently falling back to a mock answer.
- **Google Gemini Free Tier (`LLM_PROVIDER=gemini`)**:
  1. Obtain a free API key from Google AI Studio (`https://aistudio.google.com/apikey`). Note: Google AI Pro consumer subscriptions do not include Gemini API developer credits, and free-tier inputs may be used by Google for product improvement—use **only** synthetic/public documents.
  2. Set `LLM_PROVIDER=gemini`, `GEMINI_API_KEY=<your-key>`, and `GEMINI_MODEL=gemini-3.5-flash-lite` (active verified free-tier model) in `.env`.
- **Optional Local Ollama (`LLM_PROVIDER=ollama`)**:
  1. Install and run Ollama on the host (`http://localhost:11434`, reached from Docker via `http://host.docker.internal:11434`).
  2. Pull a lightweight CPU-friendly model manually (e.g., `ollama pull llama3.2:3b` or `qwen2.5:1.5b`, requiring ~2–3 GB RAM). Cipher never auto-downloads Ollama models.
- **Tests Only (`LLM_PROVIDER=mock`)**: Deterministic `MockLLMProvider` for automated Pytest verification without external quotas.

---

## API Usage Examples

All protected workspace endpoints require a valid authenticated HttpOnly `cipher_session` cookie (issued by `/api/v1/auth/register` or `/api/v1/auth/login`), a verified database `WorkspaceMembership` matching `X-Workspace-Id` (or query `workspace_id`), and a matching `X-CSRF-Token` header on mutating (`POST`, `PUT`, `PATCH`, `DELETE`) requests.

```bash
# 1. Authenticate and persist cookies + CSRF header
curl -c cookies.txt -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"owner@cipher.local","password":"CipherDevDemo!2026"}'

# 2. Retrieval search across any of the 5 strategies (keyword, vector, metadata_filtered, hybrid_rrf, hybrid_rerank)
CSRF=$(awk '$6=="cipher_csrf"{print $7}' cookies.txt)
curl -b cookies.txt -X POST http://localhost:8000/api/v1/rag/search \
  -H "X-Workspace-Id: cipher-demo" \
  -H "X-CSRF-Token: $CSRF" \
  -H "Content-Type: application/json" \
  -d '{"query":"Assay Purity COA-NVB-2026-014-R2","strategy":"hybrid_rerank","top_k":5,"min_similarity":0.0}'

# 3. Evidence-grounded RAG QA with hybrid retrieval + claim-level citation verification
curl -b cookies.txt -X POST http://localhost:8000/api/v1/rag/query \
  -H "X-Workspace-Id: cipher-demo" \
  -H "X-CSRF-Token: $CSRF" \
  -H "Content-Type: application/json" \
  -d '{"question":"What was the Assay Purity HPLC result in COA-NVB-2026-014-R2?","strategy":"hybrid_rerank","semantic_verification_mode":"hybrid","top_k":5}'
```

---

## Testing, Linting & Evaluation Commands

```bash
# Backend Ruff linter & full Phase 1–4 Pytest suite (47 tests against PostgreSQL 16 + pgvector)
docker compose exec backend ruff check app tests
docker compose exec -e TEST_DATABASE_URL=postgresql+psycopg://cipher_user:cipher_local_dev@postgres:5432/cipher_test backend pytest -v

# Frontend TypeScript check, ESLint, Vitest unit tests, production build & Playwright E2E
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix frontend run e2e

# Reproducible Phase 3 comparative benchmark, ablations & budgeted live Gemini eval
docker compose exec backend python /app/scripts/run_phase3_benchmarks.py
```

---

## Benchmark Summary, Resource Consumption & Limitations (Phases 3–4)

- **5-Strategy Retrieval Benchmark (48 answerable + 4 unanswerable + 2 isolation questions, 15 synthetic docs)**:
  - `hybrid_rerank` (`15 -> 5`): Recall@1 `0.8455`, Recall@3 `0.9948`, Recall@5 `1.0`, Precision@1 `0.9792`, MRR `0.9896`, nDCG@5 `0.9906`, mean latency `7375.15 ms`.
  - `hybrid_rrf` (`k=60`): Recall@1 `0.7517`, Recall@3 `0.9740`, Recall@5 `1.0`, Precision@1 `0.8750`, MRR `0.9288`, nDCG@5 `0.9466`, mean latency `67.62 ms`.
  - `keyword` (FTS + ID boost): Recall@1 `0.7517`, Recall@3 `0.9635`, Recall@5 `1.0`, Precision@1 `0.8750`, MRR `0.9313`, nDCG@5 `0.9488`, mean latency `12.73 ms`.
  - `vector` (Phase 2 baseline): Recall@1 `0.6997`, Recall@3 `0.9531`, Recall@5 `1.0`, Precision@1 `0.8333`, MRR `0.8983`, nDCG@5 `0.9221`, mean latency `50.04 ms`.
  - `metadata_filtered` *(reported separately with explicit/inferred filters)*: Recall@5 `0.8333`, Precision@5 `0.4229`, MRR `0.7969`, mean latency `61.74 ms` (improves precision on cleanly filtered subsets, but deterministic inferred filters reduced recall when narrowing overly aggressively).
- **Observed Memory Footprint (`docker stats --no-stream` & `/proc/self/status`)**:
  - Idle full-stack containers: `cipher_frontend` `~53.7 MiB`, `cipher_backend` `~452.1 MiB`, `cipher_postgres` `~105.6 MiB` (~611 MiB total of `7.558 GiB` Docker memory limit).
  - Under heavy CPU inference (embeddings + `BAAI/bge-reranker-base` + Pytest): `cipher_backend` measured `1.572–1.624 GiB` (`2.278 GiB` peak).
- **Remaining Limitations**:
  - **Local Development Deployment Scope**: Cookies default to `COOKIE_SECURE=false` for HTTP `localhost` development; set `COOKIE_SECURE=true` behind HTTPS reverse proxies before any network exposure, and avoid exposing development demo credentials publicly.
  - **CPU Reranker Latency**: `BAAI/bge-reranker-base` on CPU adds `~5.2–7.6 s` per query (`rerank_candidates=10` vs `15`); `hybrid_rrf` (`~68 ms`) provides a fast interactive default when low latency matters more than top-1 precision.
  - **Semantic Verification Scope**: Bounded deterministic + LLM claim checks detect numeric/date/identifier mismatches and unsupported claims but rely on single-pass verification rather than adversarial NLI guarantees or legal authority.
  - **Prompt Injection Defense Limits**: Escaped `<UNTRUSTED_SOURCE>` delimiters and system instructions resisted synthetic exfiltration tests (`0/12` leaks), but prompt-based isolation is defense-in-depth, not a cryptographic barrier.
