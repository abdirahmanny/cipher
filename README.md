# Cipher — AI Document Intelligence & Compliance Platform

> **Disclaimer**: Cipher is an independent portfolio project inspired by pharmaceutical regulatory document processing, OCR benchmarking, and RAG workflows explored during a Pfizer AI Engineering Externship. It is **not** an official Pfizer product, uses **zero** proprietary or confidential datasets, and makes **no** legally authoritative compliance determinations.

---

## Cipher Live · Public Demonstration & Walkthrough

- **Public Interactive Showcase (`Cipher Live`)**: Static zero-backend build target (`NEXT_PUBLIC_APP_MODE=live`) ready for one-click deployment on **Vercel Hobby (`$0/mo`)** using [frontend/vercel.json](./frontend/vercel.json). *(Configure `Root Directory = frontend` and set `NEXT_PUBLIC_APP_MODE=live` in Vercel after pushing.)*
- **End-to-End Video Walkthrough (`Cipher Core`)**: Follow the verified 2m 45s capture checklist and narration script in [docs/VIDEO_WALKTHROUGH_GUIDE.md](./docs/VIDEO_WALKTHROUGH_GUIDE.md), then set `NEXT_PUBLIC_WALKTHROUGH_VIDEO_URL` to enable embedded playback on `/demo/walkthrough`.
- **What Runs Where**:
  - **Cipher Live (Public Vercel Build)**: Zero-auth interactive UI serving 9 curated synthetic PDFs (~101 KB), real PDF.js rendering, citation-to-page jumping, deterministic compliance triage preview, 5-strategy retrieval trace animations, and full 105-document Phase 5 benchmark analytics from frozen sanitized Cipher Core exports (~794 KB JSON).
  - **Cipher Core (Local Docker Stack)**: Full stateful backend supporting arbitrary PDF ingestion, Tesseract/PaddleOCR/EasyOCR execution, PostgreSQL 16 + `pgvector` indexing, live Gemini / Ollama QA, Argon2id session authentication, RBAC (`Owner`/`Analyst`/`Viewer`), and immutable audit logging.

### Visual Tour (Rendered from Cipher Live Production Build)

| Cipher Live Overview & Benchmarks | Split-Pane PDF.js + OCR Inspector |
|---|---|
| ![Cipher Live Overview](./docs/screenshots/demo-home.png) | ![PDF Explorer](./docs/screenshots/demo-documents.png) |

| Evidence-Grounded QA & Claim Citations | Multi-Strategy Retrieval Rank Trace |
|---|---|
| ![Intelligence QA](./docs/screenshots/demo-intelligence.png) | ![Retrieval Trace](./docs/screenshots/demo-trace.png) |

| Deterministic Compliance Triage | 5-Tab Phase 5 Evaluation Lab |
|---|---|
| ![Compliance Findings](./docs/screenshots/demo-compliance.png) | ![Evaluation Lab](./docs/screenshots/demo-evaluation.png) |

| System Architecture & Hosting Feasibility | |
|---|---|
| ![System Architecture](./docs/screenshots/demo-architecture.png) | **Zero-Cost Dual Boundary**: Local Docker Compose (`Cipher Core`) vs. sanitized Vercel CDN showcase (`Cipher Live`). See [docs/architecture.md](./docs/architecture.md). |

---

## System Architecture: Cipher Core vs. Cipher Live

```mermaid
flowchart LR
  subgraph CORE["Cipher Core · Local Docker Compose ($0)"]
    UI["Next.js 15 App Router + PDF.js"] --> AUTH["Argon2id + HttpOnly Sessions + CSRF"]
    AUTH --> API["FastAPI Modular Monolith (api / services / repositories / models)"]
    API --> OCR["PyMuPDF + pdfplumber + Tesseract / PaddleOCR / EasyOCR"]
    API --> RAG["LlamaIndex (480 tok) + BGE-small + RRF (k=60) + BGE-reranker-base + Claim Verifier"]
    OCR --> DB["PostgreSQL 16 + pgvector (21 Tables · HNSW · Weighted GIN FTS)"]
    RAG --> DB
  end

  EXPORT["scripts/export_public_demo.py (Sanitize + Allowlist + SHA-256)"]
  DB --> EXPORT --> CDN

  subgraph LIVE["Cipher Live · Vercel Hobby Tier ($0)"]
    CDN["frontend/public/demo-{data,pdfs}"] --> DEMO["Interactive /demo/* Showcase (No Auth, No DB, No API Keys)"]
  end
```

See [docs/architecture.md](./docs/architecture.md) and [ARCHITECTURE.md](./ARCHITECTURE.md) for hosting feasibility numbers (`1.154 GiB` runtime RAM / `4.15 GiB` PaddleOCR peak vs `500–512 MB` free PaaS container ceilings) and boundary rationale.

---

## Overview & Implemented Capabilities

- **Phase 1 — Document Intelligence Pipeline**: Single/multi-PDF upload with `%PDF-` magic-byte & PyMuPDF validation, workspace-scoped SHA-256 deduplication, PyMuPDF/`pdfplumber` extraction routing to sequential Tesseract (default), PaddleOCR, or EasyOCR adapters, subprocess-isolated CER/WER OCR benchmarking, logical document splitting for bundled packets, deterministic classification, structured metadata provenance, and rule-based compliance analysis.
- **Phase 2 — Core RAG**: Segment-aware LlamaIndex `SentenceSplitter` (`480` tokens, `64` overlap), singleton CPU `BAAI/bge-small-en-v1.5` (384-dim) embeddings into canonical `document_chunks` (`vector(384)` + GIN `search_tsv`), atomic `INDEX` job tracking, `<UNTRUSTED_SOURCE>` prompt hardening, `GeminiProvider` / `OllamaProvider` / `MockLLMProvider`, and structural DB citation validation.
- **Phase 3 — Advanced RAG & Retrieval Benchmarking**: Weighted PostgreSQL FTS (`simple` IDs + `english` body), interchangeable strategies (`keyword`, `vector`, `metadata_filtered`, `hybrid_rrf`, `hybrid_rerank` using lazy CPU `BAAI/bge-reranker-base`), context deduplication preserving cross-document conflicts, claim-level deterministic + semantic citation verification, single-pass bounded correction, and `RetrievalTrace` persistence.
- **Phase 4 — Full-Stack Enterprise Platform & RBAC**: Argon2id password hashing, HttpOnly `cipher_session` cookies, double-submit CSRF tokens, centralized `Owner` / `Analyst` / `Viewer` RBAC across APIs and protected PDF downloads, last-owner protection, expiring invitations, sanitized `audit_events`, and dark-slate Next.js 15 App Router UI.
- **Phase 5 — Reliability, Optimization, Observability & Expanded Eval**: 105-doc / 1,553-chunk synthetic regulatory corpus, dev (`50` Qs) & held-out (`166` retrieval Qs, `48` generation ablations, `105` compliance cases, `30` OCR/DI cases, `16` adversarial prompts) evaluations, pgvector HNSW indexing (`EXPLAIN ANALYZE`), `CPU_TORCH_THREADS=4` tuning, experimental `adaptive` routing, workspace-isolated LRU+TTL caches, `/health/ready`, Prometheus/JSON metrics, load testing, and GitHub Actions CI.
- **Phase 6 — Public Demonstration, Verification & Portfolio Polish**: Dual `Core`/`Live` Next.js architecture, `scripts/export_public_demo.py`, 7-page interactive `/demo/*` web app with PDF.js page jumps and 9-stage ranking trace animations, `vercel.json`, multi-mode CI builds, walkthrough guide, and portfolio handoff kit.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Backend** | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, `argon2-cffi`, Pytest, Ruff |
| **Document & OCR** | PyMuPDF (`fitz`), pdfplumber, OpenCV (`opencv-python-headless`), Tesseract, PaddleOCR, EasyOCR |
| **RAG & Evaluation** | `sentence-transformers` (`BAAI/bge-small-en-v1.5`, `BAAI/bge-reranker-base`), `llama-index-core`, RRF (`k=60`), `google-genai`, Ollama HTTP |
| **Database** | PostgreSQL 16 + `pgvector` (HNSW + exact cosine) + weighted `tsvector` GIN FTS |
| **Frontend** | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Lucide, Recharts, `pdfjs-dist`, TanStack Query, Zod, Vitest, Playwright |
| **Infrastructure & CI** | Docker Compose (`postgres`, `backend`, `frontend`), Vercel Hobby (`frontend/vercel.json`), GitHub Actions CI |

---

## Verified Phase 5 Benchmark Highlights

Measured on `phase5-heldout-v1` (**105 synthetic documents**, **1,553 chunks**, **166 held-out questions**: 140 answerable, 20 unanswerable, 6 cross-workspace isolation):

| Strategy | Recall@1 | Recall@5 | MRR | nDCG@5 | Mean Latency | Isolation |
|---|---|---|---|---|---|---|
| **`hybrid_rerank`** *(BGE `10→5`)* | `0.9357` | **`1.0000`** | **`0.9964`** | **`0.9901`** | `4032.6 ms` | `100%` |
| **`adaptive`** *(experimental)* | `0.9071` | **`1.0000`** | `0.9774` | `0.9758` | `2922.9 ms` | `100%` |
| **`hybrid_rrf`** *(k=60)* | `0.5786` | `0.9929` | `0.7921` | `0.8416` | `216.8 ms` | `100%` |
| **`keyword`** *(weighted GIN)* | `0.8286` | `0.9893` | `0.9273` | `0.9388` | `184.5 ms` | `100%` |
| **`vector`** *(exact cosine)* | `0.2714` | `0.5750` | `0.4366` | `0.4484` | **`25.4 ms`** | `100%` |

- **Live Gemini Verification (`gemini-3.5-flash-lite`, 8 queries)**: `100%` citation correctness, `100%` faithfulness, `93.75%` deterministic fact match, `100%` prompt-injection resistance across `12/12` adversarial cases (`0` secret leaks).
- **Document Intelligence & Compliance**: `92.38%` (`97/105`) classification accuracy; deterministic compliance rule evaluation (`105` cases) achieved Precision `0.5000`, Recall `0.8000`, F1 `0.6154` (document-level F1 `0.7529`, severity accuracy `1.0000`) with honest false-positive trade-offs from conservative ambiguity flags.
- **Full Reports**: [EVALUATION.md](./EVALUATION.md), [PERFORMANCE.md](./PERFORMANCE.md), [SECURITY.md](./SECURITY.md), and [docs/PORTFOLIO_HANDOFF.md](./docs/PORTFOLIO_HANDOFF.md).

---

## Reproducible Quickstart

### Option A — Cipher Core (Full Local Docker Stack)

**Prerequisites & Host Sizing**:
- Docker Desktop / Docker Engine with Compose v2 *(tested with 7.56 GiB Docker RAM allocation, 8 logical CPUs, ~7 GB disk for container images + cached Hugging Face weights)*. Optional host Node 22 for local frontend/E2E runs.
- Cold image build takes several minutes; first embedding/reranker inference downloads `BAAI/bge-small-en-v1.5` and `BAAI/bge-reranker-base` into the persistent `huggingface_cache` Docker volume (`CPU`-only execution).

**First-time setup** *(never overwrite an existing `.env` containing your API keys)*:

```bash
# 1. Clone and enter repository
git clone https://github.com/abdirahmanny/cipher.git
cd cipher

# 2. Create local env file only if it does not already exist (set LLM_PROVIDER=gemini + GEMINI_API_KEY, or leave default/ollama)
test -f .env || cp .env.example .env

# 3. Build and start PostgreSQL 16 (pgvector), FastAPI backend, and Next.js frontend
docker compose up -d --build postgres backend frontend

# 4. Apply database migrations and seed synthetic demo workspace (cipher-demo)
docker compose exec backend alembic upgrade head
docker compose exec backend python /app/scripts/seed_phase4_demo.py
```

**Everyday restart**:

```bash
docker compose up -d
```

**Endpoints & Minimal Smoke Test**:
- **Frontend UI**: `http://localhost:3000`
- **API Readiness & OpenAPI Docs**: `http://localhost:8000/health/ready` · `http://localhost:8000/docs`
- Development accounts (`cipher-demo`, never expose publicly): **Owner (`Minato`)** `owner@cipher.local`, **Analyst (`Light Yagami`)** `analyst@cipher.local`, **Viewer (`Thorfinn`)** `viewer@cipher.local` (default password: `CipherDevDemo!2026`).
- **Quick Smoke Check**: Run `curl http://localhost:8000/health/ready` (returns `status: ready` + Postgres/worker OK), sign in at `http://localhost:3000`, and upload `sample_documents/01_digital_coa_novabiologics.pdf` to verify extraction, indexing, compliance, and search. *(Note: Clean from-scratch OS reinstall was not re-tested after seeding persistent volumes; verification ran against the live Docker Compose stack.)*

### Option B — Cipher Live (Standalone Zero-Backend Frontend / Vercel Deploy)

```bash
# Regenerate sanitized public showcase JSON + PDFs from running Cipher Core (optional)
docker compose exec backend python /app/scripts/export_public_demo.py --no-live-rag

# Run Cipher Live production build locally on port 3001 (no Postgres/FastAPI required)
cd frontend
NEXT_PUBLIC_APP_MODE=live npm run build
NEXT_PUBLIC_APP_MODE=live npx next start -p 3001
```

To deploy **Cipher Live** on **Vercel Hobby (`$0/mo`)**:
1. Import repository `abdirahmanny/cipher` in Vercel.
2. Set **Root Directory** to `frontend`.
3. Add environment variable **`NEXT_PUBLIC_APP_MODE=live`** *(and optionally `NEXT_PUBLIC_WALKTHROUGH_VIDEO_URL=<unlisted YouTube or MP4 URL>` and `NEXT_PUBLIC_SITE_URL`)*.
4. Deploy — `frontend/vercel.json` handles build commands, security headers, and fixture cache headers automatically.

---

## Testing, Linting & Resource Summary

```bash
# Backend lint + full Pytest suite (Phase 1–6 against PostgreSQL 16 + pgvector)
docker compose exec backend ruff check app tests
docker compose exec -e TEST_DATABASE_URL=postgresql+psycopg://cipher_user:cipher_local_dev@postgres:5432/cipher_test backend pytest -v

# Frontend TypeScript, ESLint, Vitest, dual-mode builds, and Playwright E2E
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
NEXT_PUBLIC_APP_MODE=live npm --prefix frontend run build
npm --prefix frontend run e2e
```

**Observed Local Resource Footprint (`docker stats --no-stream`, Phases 4–5)**:
- `cipher_backend`: `1.154 GiB` active RSS (PyTorch CPU + BGE embeddings/reranker loaded; subprocess PaddleOCR peak `4,245.29 MiB` vs Tesseract `278.34 MiB`)
- `cipher_postgres`: `103.4 MiB` (`1,553` chunks + HNSW `3,160 kB` + weighted GIN)
- `cipher_frontend`: `51.62 MiB`

---

## Repository Guides

- [ROADMAP.md](./ROADMAP.md) · [DESIGN.md](./DESIGN.md) · [ARCHITECTURE.md](./ARCHITECTURE.md) · [docs/architecture.md](./docs/architecture.md)
- [EVALUATION.md](./EVALUATION.md) · [PERFORMANCE.md](./PERFORMANCE.md) · [SECURITY.md](./SECURITY.md)
- [docs/VIDEO_WALKTHROUGH_GUIDE.md](./docs/VIDEO_WALKTHROUGH_GUIDE.md) · [docs/PORTFOLIO_HANDOFF.md](./docs/PORTFOLIO_HANDOFF.md)
