# Cipher — AI Document Intelligence & Compliance Platform

> **Disclaimer**: Cipher is an independent portfolio project inspired by pharmaceutical regulatory document processing, OCR benchmarking, and RAG workflows explored during a Pfizer AI Engineering Externship. It is **not** an official Pfizer product, uses **zero** proprietary or confidential datasets, and makes **no** legally authoritative compliance determinations.

---

## Overview

**Cipher** is a modular-monolith document intelligence, deterministic compliance validation, and (in subsequent phases) evidence-grounded RAG platform designed to operate strictly at **$0 monetary cost**.

### Implemented Capabilities (Phase 1)

- **Multi-Document PDF Ingestion & Deduplication**: Single/multi-PDF upload, extension/MIME/`%PDF-` magic-byte/PyMuPDF structural validation, encrypted/corrupted PDF rejection, SHA-256 workspace-scoped duplicate detection, and UUID-keyed private local storage (`LocalStorageBackend`).
- **Intelligent Page-Level Extraction & OCR Routing**: Uses `PyMuPDF` (`fitz`) and `pdfplumber` for digital text, word bounding boxes, and tables; routes scanned, low-text, or garbled-encoding pages to OCR while skipping blank pages with explicit warnings.
- **Modular OCR Engine & Reproducible Benchmarking**: Shared `OCREngine` adapter interface for **Tesseract** (default), **PaddleOCR**, and **EasyOCR** with selective OpenCV preprocessing (grayscale, skew-thresholded deskewing, noise-gated bilateral denoising, dynamic-range-gated adaptive thresholding). Sequential multi-engine benchmarks compute CER, WER, latency, and failure rate using spawned subprocess isolation to reclaim C++/PyTorch memory between engines.
- **Bundled PDF Segmentation & Classification**: Explainable boundary detection (page-number resets, document headings, identifier transitions, cover metadata blocks, and continuation guards) plus deterministic rule-based classification (`supplier_data_form`, `vendor_certificate`, `certificate_of_analysis`, `compliance_form`, `manufacturing_record`, `unknown`), flagging ambiguous segments for human review.
- **Structured Metadata Extraction & Provenance**: Regex and structural extraction for title, document identifier, organization, vendor, manufacturer, document type, revision, effective/expiration/review dates, and approval info—preserving `source_page`, `supporting_text`, `extraction_method`, `validation_status`, and cross-page `conflicts`. Missing values are never fabricated.
- **Deterministic Compliance Rule Engine + Human Review**: Configurable workspace rules (`MISSING_REQUIRED_METADATA`, `INVALID_DATE_FORMAT`, `EXPIRED_DOCUMENT`, `OVERDUE_REVIEW` configurable 3–4 year demonstration policy, `MISSING_APPROVAL_INFO`, `DATE_INCONSISTENCY`, `INCONSISTENT_IDENTIFIERS`, `CONFLICTING_METADATA`, `AMBIGUOUS_SEGMENT_OR_CLASSIFICATION`) with `OPEN`/`APPROVED`/`REJECTED`/`CORRECTED` human review tracking.
- **Persistent Job Pipeline & Recovery**: Bounded `ThreadPoolExecutor` worker (`WORKER_MAX_CONCURRENCY=1`) backed by PostgreSQL `processing_jobs` records, idempotent artifact replacement on retry/reprocess, and startup recovery for interrupted `RUNNING` jobs.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Backend (Implemented)** | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Pytest, Ruff |
| **Document & OCR (Implemented)** | PyMuPDF (`fitz`), pdfplumber, OpenCV (`opencv-python-headless`), Tesseract, PaddleOCR, EasyOCR |
| **Database (Implemented)** | PostgreSQL 16 + `pgvector` extension enabled |
| **AI & RAG (Phase 2–3)** | Hugging Face (`BAAI/bge-small-en-v1.5`, `BAAI/bge-reranker-base`), LlamaIndex, Gemini Free Tier / Ollama, Ragas |
| **Frontend (Phase 4)** | Next.js (App Router), React, TypeScript, Tailwind CSS, `shadcn/ui`, Recharts, PDF.js |
| **Infrastructure** | Docker, Docker Compose (zero-cost local volumes for Postgres, storage, and OCR model caches) |

---

## Project Status

- **Phase 0 — Initialization and Architecture**: Complete
- **Phase 1 — Document Intelligence Pipeline**: Complete
- **Next Phase**: **Phase 2 — Core RAG** *(awaiting explicit approval)*
- See [ROADMAP.md](./ROADMAP.md) and [ARCHITECTURE.md](./ARCHITECTURE.md) for details.

---

## Quickstart (Docker Compose)

1. **Copy environment template (optional override for local dev)**:
   ```bash
   cp .env.example .env
   ```
   *(Default local dev values are already wired in `docker-compose.yml` for zero-setup startup.)*

2. **Build and start PostgreSQL 16 (`pgvector`) + FastAPI backend**:
   ```bash
   docker compose up -d --build postgres backend
   ```

3. **Run Alembic database migrations**:
   ```bash
   docker compose exec backend alembic upgrade head
   ```

4. **Generate synthetic sample PDFs (if regenerating)**:
   ```bash
   docker compose exec backend python /app/scripts/generate_sample_documents.py
   ```

5. **Verify API health**:
   ```bash
   curl http://localhost:8000/health
   ```
   Interactive OpenAPI docs are available at `http://localhost:8000/docs`.

---

## Processing Pipeline & OCR Configuration

### End-to-End Pipeline
`PDF Upload -> Validation -> Workspace SHA-256 Deduplication -> Processing Job -> Page Extraction & Conditional OCR -> Bundled Segmentation -> Classification -> Metadata Extraction & Validation -> Compliance Rule Evaluation -> PostgreSQL Persistence`

### Digital-vs-OCR Routing Heuristics
A page is treated as digitally usable when:
- Non-whitespace characters >= `OCR_PAGE_TEXT_MIN_CHARS` (default `50`), AND
- Valid >=2-alphanumeric-char words >= `OCR_PAGE_MIN_WORDS` (default `8`), AND
- Garbled/control character ratio <= `OCR_MAX_GARBLED_RATIO` (default `0.15`).

Pages failing these checks are rendered at `OCR_RENDER_DPI` (default `250`). Blank pages (zero embedded text, `<1%` image coverage, pixel std `<2.0`) are skipped with a `blank_or_nearly_blank_page` warning. Scanned/garbled pages route to `OCR_PRIMARY_ENGINE` (`tesseract` by default, or `paddleocr` / `easyocr` via environment variables).

### OCR Engine Policy & Resource Guardrails
- **Normal ingestion**: Loads only `OCR_PRIMARY_ENGINE` (and optionally `OCR_FALLBACK_ENGINE` on failure).
- **Comparative benchmarking**: `OCRBenchmarkService` executes engines sequentially in isolated `spawn` subprocesses (`len(engines) > 1`) so PaddlePaddle and PyTorch C++ memory heaps are reclaimed by the OS between engines. `EasyOCRAdapter` caps `canvas_size=1600, mag_ratio=1.0` to stay within the 7.56 GB Docker memory budget on CPU.

---

## API Usage Examples

All workspace-scoped endpoints accept `X-Workspace-Id` (UUID or slug; defaults to the seeded `default` workspace). **Note**: `X-Workspace-Id` is workspace scoping only and is **not** production authentication (scheduled for Phase 4).

```bash
# 1. Create an isolated workspace
curl -X POST http://localhost:8000/api/v1/workspaces \
  -H "Content-Type: application/json" \
  -d '{"name":"Regulatory Sandbox","slug":"reg-sandbox"}'

# 2. Upload one or more PDFs
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "X-Workspace-Id: reg-sandbox" \
  -F "files=@sample_documents/05_bundled_regulatory_packet.pdf"

# 3. Poll job status
curl -H "X-Workspace-Id: reg-sandbox" http://localhost:8000/api/v1/jobs/<job_id>

# 4. Inspect extracted pages, segments, metadata, and compliance findings
curl -H "X-Workspace-Id: reg-sandbox" http://localhost:8000/api/v1/documents/<doc_id>/pages
curl -H "X-Workspace-Id: reg-sandbox" http://localhost:8000/api/v1/documents/<doc_id>/segments
curl -H "X-Workspace-Id: reg-sandbox" http://localhost:8000/api/v1/documents/<doc_id>/metadata
curl -H "X-Workspace-Id: reg-sandbox" http://localhost:8000/api/v1/documents/<doc_id>/findings

# 5. Human review on a compliance finding
curl -X PATCH http://localhost:8000/api/v1/compliance/findings/<finding_id> \
  -H "X-Workspace-Id: reg-sandbox" \
  -H "Content-Type: application/json" \
  -d '{"review_status":"APPROVED","reviewer_notes":"Verified against source page."}'

# 6. Run sequential OCR benchmark
curl -X POST http://localhost:8000/api/v1/benchmarks/ocr \
  -H "Content-Type: application/json" \
  -d '{"engines":["tesseract","paddleocr","easyocr"],"preprocess":true,"dpi":200}'
```

---

## Testing & Linting Commands

```bash
# Run Ruff linter inside Docker
docker compose exec backend ruff check app tests

# Run full Pytest suite (SQLite isolated)
docker compose exec backend pytest

# Run full Pytest suite against PostgreSQL 16
docker compose exec -e TEST_DATABASE_URL=postgresql+psycopg://cipher_user:cipher_local_dev@postgres:5432/cipher_test backend pytest

# Run reproducible 3-engine OCR benchmark script
docker compose exec backend python /app/scripts/run_ocr_benchmark.py
```

---

## Known Limitations (Phase 1)

1. **No Production Auth/RBAC Yet**: `X-Workspace-Id` isolates workspace queries structurally but does not authenticate users or enforce RBAC (planned for Phase 4).
2. **CPU OCR Latency**: Tesseract processes pages in <1s, whereas PaddleOCR (~7.8s/page) and EasyOCR (~40s/page on CPU) are significantly slower; EasyOCR/PaddleOCR download English weights into Docker volumes on first invocation.
3. **Layout Recovery Metric**: Ground-truth bounding boxes/reading-order layout annotations are not yet included in `synthetic-ocr-gt-v1`, so layout recovery is explicitly reported as `unavailable` rather than fabricated.
4. **Regex Metadata Extraction**: Deterministic regex patterns require explicit label-value formatting (`Label: Value`); irregular prose layouts without labels are left `missing` rather than guessed (optional structured LLM fallback is deferred to later phases).
5. **Single-Node Background Worker**: `BoundedJobWorker` uses an in-process `ThreadPoolExecutor` (`max_workers=1`) with startup recovery for interrupted `RUNNING` jobs, which is intentionally non-distributed.
