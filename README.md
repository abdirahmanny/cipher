# Cipher

Document intelligence, compliance analysis, and hybrid RAG for regulatory PDFs.

Cipher was built as an independent portfolio project inspired by pharmaceutical regulatory document extraction, OCR benchmarking, and RAG workflows explored during a Pfizer AI Engineering Externship. It uses synthetic documents only, is not an official Pfizer product, and does not provide legal compliance determinations.

| Cipher Live | Grounded Intelligence & Evidence |
|---|---|
| ![Cipher Live Home](./docs/screenshots/demo-home.png) | ![Cipher Live Intelligence](./docs/screenshots/demo-intelligence.png) |

## How It Works

Cipher runs in two modes from the same codebase at zero infrastructure cost:

- **Cipher Core (local Docker Compose):** Full FastAPI + PostgreSQL 16 (`pgvector`) + Next.js 15 stack supporting multi-PDF ingestion, conditional OCR (`PyMuPDF` / `pdfplumber` → `Tesseract`, `PaddleOCR`, or `EasyOCR`), deterministic metadata/compliance rules, hybrid retrieval, live Gemini/Ollama QA, Argon2id auth, RBAC (`Owner`, `Analyst`, `Viewer`), and audit logging.
- **Cipher Live (static Next.js export on Vercel):** Zero-backend showcase (`NEXT_PUBLIC_APP_MODE=live`) serving sanitized JSON exports and 9 synthetic PDFs via `scripts/export_public_demo.py`, keeping local database state, secrets, and `4.15 GiB` peak OCR worker footprints off free-tier containers.

```mermaid
flowchart LR
  UI["Next.js 15 + PDF.js"] --> API["FastAPI (Auth · RBAC · Bounded Worker)"]
  API --> DI["PyMuPDF + pdfplumber + Tesseract/Paddle/EasyOCR"]
  API --> RAG["LlamaIndex (480 tok) + BGE Embeddings + FTS/pgvector RRF + BGE Reranker"]
  DI --> DB["PostgreSQL 16 + pgvector (HNSW + Weighted GIN)"]
  RAG --> DB
  DB -->|"export_public_demo.py (scrub + SHA-256 verify)"| LIVE["Vercel Static Showcase (/demo/*)"]
```

## Capabilities

- **PDF Extraction & Conditional OCR:** Magic-byte (`%PDF-`) and active-action (`/JavaScript`, `/JS`, `/Launch`) validation, SHA-256 workspace deduplication, page-level quality gating between native extraction and sequential OCR (`Tesseract` default at `280 MiB` peak RSS vs `PaddleOCR` `4,212 MiB` / `EasyOCR` `2,201 MiB`), and bundled packet segmentation.
- **Deterministic Compliance & Metadata:** Regex + structural extraction across 10 regulatory document types with per-field page provenance and cross-page conflict detection; deterministic rules check expiration, review intervals, missing/conflicting fields, invalid dates, and ambiguous classifications for human review.
- **Hybrid Retrieval & Grounded QA:** LlamaIndex `SentenceSplitter` (`480` tokens, `64` overlap) into canonical `document_chunks` combining `vector(384)` (`BAAI/bge-small-en-v1.5`) and weighted PostgreSQL `tsvector` (`simple` IDs + `english` body) via RRF (`k=60`), optional `BAAI/bge-reranker-base` cross-encoding, identifier-aware `adaptive` routing, evidence-gated abstention, `<UNTRUSTED_SOURCE>` prompt isolation, and claim-level citation verification.
- **Auth & Access Control:** Argon2id password hashing, SHA-256 hashed server-managed `HttpOnly` sessions, double-submit CSRF tokens, login rate limiting, workspace-scoped LRU+TTL caching, and server-side RBAC enforcement before retrieval or downloads.

## Stack

- **Backend:** Python 3.11, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, PostgreSQL 16 + `pgvector`, `argon2-cffi`, Pytest, Ruff
- **OCR & NLP:** PyMuPDF, `pdfplumber`, OpenCV, Tesseract, PaddleOCR, EasyOCR, `sentence-transformers` (`BAAI/bge-small-en-v1.5`, `BAAI/bge-reranker-base`), `llama-index-core`, `google-genai`, Ollama
- **Frontend:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, TanStack Query, `pdfjs-dist`, Recharts, Zod, Vitest, Playwright

## Evaluation Summary

Measured on the synthetic benchmark corpus (`105` documents, `1,553` chunks, `166` held-out questions: `140` answerable, `20` unanswerable, `6` workspace isolation):

| Strategy | Recall@1 | Recall@5 | MRR | nDCG@5 | Mean Latency | Isolation |
|---|---:|---:|---:|---:|---:|---:|
| **`hybrid_rerank`** (`10 → 5`, CPU BGE) | `0.9357` | **`1.0000`** | **`0.9964`** | **`0.9916`** | `3,307.7 ms` | `100%` |
| **`adaptive`** (RRF + conditional rerank) | `0.9000` | **`1.0000`** | `0.9726` | `0.9737` | `1,949.1 ms` | `100%` |
| **`hybrid_rrf`** (`20+20`, `k=60`) | `0.6714` | **`1.0000`** | `0.8476` | `0.8858` | `206.1 ms` | `100%` |
| **`keyword`** (weighted GIN + ID boost) | `0.8500` | `0.9893` | `0.9386` | `0.9472` | `217.9 ms` | `100%` |
| **`vector`** (`bge-small` exact cosine) | `0.2714` | `0.5750` | `0.4366` | `0.4484` | **`52.6 ms`** | `100%` |

- **Live Gemini (`gemini-3.5-flash-lite`, `20` stratified held-out questions, `adaptive`):** `100%` citation correctness, `100%` faithfulness, `0.9062` citation completeness, `0.9688` context recall, `0.75` answerable success (`25%` honest refusal where multi-page evidence fell outside top-5 context), `0.75` unanswerable/isolation refusal accuracy, and `5/5` live adversarial pass (`16/16` offline, `0` secret leaks).
- **Document Intelligence & Compliance (`105` docs):** `100%` (`105/105`) classification accuracy across 10 categories; deterministic compliance rules reached **Precision `0.9302` / Recall `1.0000` / F1 `0.9639`** (`TP=40, FP=3, FN=0`, up from `0.6154` pre-audit F1 after fixing expired-vs-overdue overlap and street-address filtering).

Detailed methodologies, pre-audit baselines, hardware sizing, and limitations are documented in [EVALUATION.md](./EVALUATION.md), [PERFORMANCE.md](./PERFORMANCE.md), [ARCHITECTURE.md](./ARCHITECTURE.md), and [SECURITY.md](./SECURITY.md).

## Quickstart

### Cipher Core (Docker Compose)

Requires Docker with ~7.5 GiB RAM allocation and ~7 GB disk for images + Hugging Face model cache (`huggingface_cache` volume).

```bash
git clone https://github.com/abdirahmanny/cipher.git
cd cipher
test -f .env || cp .env.example .env

# Start Postgres (pgvector), FastAPI, and Next.js
docker compose up -d --build

# Run migrations and seed synthetic demo workspace (cipher-demo)
docker compose exec backend alembic upgrade head
docker compose exec backend python /app/scripts/seed_phase4_demo.py
```

- UI: `http://localhost:3000` · API & OpenAPI: `http://localhost:8000/docs` · Readiness: `http://localhost:8000/health/ready`
- Local seeded accounts (`cipher-demo`, dev only): `owner@cipher.local` (**Minato**, Owner), `analyst@cipher.local` (**Light Yagami**, Analyst), `viewer@cipher.local` (**Thorfinn**, Viewer) — password `CipherDevDemo!2026`.

### Cipher Live (Static Showcase)

```bash
cd frontend
NEXT_PUBLIC_APP_MODE=live npm run build
NEXT_PUBLIC_APP_MODE=live npx next start -p 3001
```

For **Vercel Hobby (`$0/mo`)**: set Root Directory to `frontend`, add `NEXT_PUBLIC_APP_MODE=live` (and optional `NEXT_PUBLIC_WALKTHROUGH_VIDEO_URL`), and ensure Deployment Protection is off for public access. Walkthrough recording steps live in [docs/VIDEO_WALKTHROUGH_GUIDE.md](./docs/VIDEO_WALKTHROUGH_GUIDE.md).

## Verification Commands

```bash
# Backend lint & test suite (Postgres 16 + pgvector)
docker compose exec -e TEST_DATABASE_URL=postgresql+psycopg://cipher_user:cipher_local_dev@postgres:5432/cipher_test backend bash -c "ruff check app tests scripts && pytest -v"

# Frontend typecheck, lint, unit tests, builds & E2E
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
NEXT_PUBLIC_APP_MODE=live npm --prefix frontend run build
```

## Docs

- [ARCHITECTURE.md](./ARCHITECTURE.md) · [DESIGN.md](./DESIGN.md) · [EVALUATION.md](./EVALUATION.md) · [PERFORMANCE.md](./PERFORMANCE.md) · [SECURITY.md](./SECURITY.md) · [docs/VIDEO_WALKTHROUGH_GUIDE.md](./docs/VIDEO_WALKTHROUGH_GUIDE.md)
