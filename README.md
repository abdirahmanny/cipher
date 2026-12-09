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
- **Canonical PostgreSQL + `pgvector` Storage**: Single `document_chunks` table managed via Alembic (`0002_phase2_rag`) storing `vector(384)` embeddings, `search_tsv` (`tsvector` + GIN index for Phase 3 hybrid search), chunking/embedding versions, and metadata snapshots—avoiding redundant LlamaIndex `PGVectorStore` tables.
- **Atomic Indexing & Reprocessing**: Separate `indexing_status` tracking on `documents` (`NOT_INDEXED | QUEUED | INDEXING | INDEXED | FAILED`), unchanged-digest skip logic, atomic chunk replacement, failure preservation of previously valid chunks, and interrupted `INDEX` job recovery.
- **Workspace-Scoped Semantic Retrieval**: Exact cosine similarity search (`pgvector` `cosine_distance` -> `similarity_score = 1 - cosine_distance`) pre-filtered by `workspace_id`, `indexing_status == 'INDEXED'`, `document_ids`, `doc_type`, `doc_identifier`, `organization`, `vendor_name`, and `manufacturer`, exposed directly and through `CipherLlamaIndexRetriever`.
- **LLM Provider Abstraction & Grounded QA**: `LLMProvider` interface with `GeminiProvider` (`google-genai` free tier, timeout + bounded `429`/transient retry), `OllamaProvider` (optional local HTTP), and `MockLLMProvider` (tests-only). Enforces `<UNTRUSTED_SOURCE>` delimiters, token context budgets (`RAG_MAX_CONTEXT_TOKENS=2200`), insufficient-evidence short-circuiting, structural citation validation against retrieved workspace chunks, and PostgreSQL query/citation persistence (`conversations`, `messages`, `citations`).
- **Foundational Retrieval Evaluation**: 22-question reproducible dataset (`evaluation/datasets/phase2_rag_eval.json`) measuring Recall@K, Precision@K, MRR, retrieval latency, and workspace isolation.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Backend (Implemented)** | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Pytest, Ruff |
| **Document & OCR (Implemented)** | PyMuPDF (`fitz`), pdfplumber, OpenCV (`opencv-python-headless`), Tesseract, PaddleOCR, EasyOCR |
| **Core RAG & Embeddings (Implemented)** | `sentence-transformers` (`BAAI/bge-small-en-v1.5`, 384-dim CPU), `llama-index-core`, `llama-index-embeddings-huggingface`, `google-genai`, optional Ollama HTTP |
| **Database (Implemented)** | PostgreSQL 16 + `pgvector` + GIN `tsvector` |
| **Advanced RAG & Eval (Phase 3 / 5)** | Hybrid FTS + Vector RRF, `BAAI/bge-reranker-base`, Ragas (local/free-tier) |
| **Frontend (Phase 4)** | Next.js (App Router), React, TypeScript, Tailwind CSS, `shadcn/ui`, Recharts, PDF.js |
| **Infrastructure** | Docker, Docker Compose (persistent named volumes for Postgres, storage, OCR caches, Hugging Face cache) |

---

## Project Status

- **Phase 0 — Initialization and Architecture**: Complete
- **Phase 1 — Document Intelligence Pipeline**: Complete
- **Phase 2 — Core RAG**: Complete
- **Next Phase**: **Phase 3 — Advanced RAG & Retrieval Benchmarking** *(awaiting explicit approval)*
- See [ROADMAP.md](./ROADMAP.md) and [ARCHITECTURE.md](./ARCHITECTURE.md) for details.

---

## Quickstart (Docker Compose)

1. **Copy environment template (optional override for local dev)**:
   ```bash
   cp .env.example .env
   ```
   *(Never commit `.env` or API keys. Only `sample_documents/` synthetic/public files should be used with external free-tier APIs.)*

2. **Build and start PostgreSQL 16 (`pgvector`) + FastAPI backend**:
   ```bash
   docker compose up -d --build postgres backend
   ```

3. **Run Alembic database migrations**:
   ```bash
   docker compose exec backend alembic upgrade head
   ```

4. **Verify API health**:
   ```bash
   curl http://localhost:8000/health
   ```
   Interactive OpenAPI docs are available at `http://localhost:8000/docs`.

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
  2. Set `LLM_PROVIDER=gemini`, `GEMINI_API_KEY=<your-key>`, and `GEMINI_MODEL=gemini-3.8-flash` (or another verified active free-tier Flash model) in `.env`.
- **Optional Local Ollama (`LLM_PROVIDER=ollama`)**:
  1. Install and run Ollama on the host (`http://localhost:11434`, reached from Docker via `http://host.docker.internal:11434`).
  2. Pull a lightweight CPU-friendly model manually (e.g., `ollama pull llama3.2:3b` or `qwen2.5:1.5b`, requiring ~2–3 GB RAM). Cipher never auto-downloads Ollama models.
- **Tests Only (`LLM_PROVIDER=mock`)**: Deterministic `MockLLMProvider` for automated Pytest verification without external quotas.

---

## API Usage Examples

All workspace-scoped endpoints accept `X-Workspace-Id` (UUID or slug; defaults to `default`). **Note**: `X-Workspace-Id` is workspace scoping only and is **not** production authentication (scheduled for Phase 4).

```bash
# 1. Index (or force re-index) an existing processed document
curl -X POST "http://localhost:8000/api/v1/documents/<doc_id>/index?force=false" \
  -H "X-Workspace-Id: default"

# 2. Check indexing status and list chunks
curl -H "X-Workspace-Id: default" http://localhost:8000/api/v1/documents/<doc_id>/indexing-status
curl -H "X-Workspace-Id: default" http://localhost:8000/api/v1/documents/<doc_id>/chunks

# 3. Semantic search (works without an LLM API key)
curl -X POST http://localhost:8000/api/v1/rag/search \
  -H "X-Workspace-Id: default" \
  -H "Content-Type: application/json" \
  -d '{"query":"What was the Assay Purity HPLC result?","top_k":5,"min_similarity":0.35}'

# 4. Evidence-grounded RAG question answering (requires configured Gemini or Ollama provider)
curl -X POST http://localhost:8000/api/v1/rag/query \
  -H "X-Workspace-Id: default" \
  -H "Content-Type: application/json" \
  -d '{"question":"What was the Assay Purity HPLC result for NovaBiologics?","top_k":5}'

# 5. View persisted RAG query history
curl -H "X-Workspace-Id: default" http://localhost:8000/api/v1/rag/queries

# 6. Run Phase 2 retrieval evaluation
curl -X POST http://localhost:8000/api/v1/evaluations/retrieval \
  -H "X-Workspace-Id: default" \
  -H "Content-Type: application/json" \
  -d '{"top_k":5,"min_similarity":0.0,"include_generation":false}'
```

---

## Testing, Linting & Evaluation Commands

```bash
# Run Ruff linter inside Docker
docker compose exec backend ruff check app tests

# Run full Phase 1 + Phase 2 Pytest suite against PostgreSQL 16 + pgvector
docker compose exec -e TEST_DATABASE_URL=postgresql+psycopg://cipher_user:cipher_local_dev@postgres:5432/cipher_test backend pytest

# Run reproducible 22-question Phase 2 retrieval evaluation
docker compose exec backend python /app/scripts/run_rag_evaluation.py
```

---

## Resource Consumption & Known Limitations (Phase 2)

- **Observed Memory Footprint (`docker stats`)**:
  - `cipher_postgres`: ~`84 MiB` idle/evaluation.
  - `cipher_backend`: ~`161 MiB` idle before embedding load; ~`414 MiB` with `BAAI/bge-small-en-v1.5` loaded in memory (well within the `7.56 GiB` Docker limit).
- **No Production Auth/RBAC Yet**: `X-Workspace-Id` isolates workspace queries structurally in repositories/SQL, not authenticated users (deferred to Phase 4). Do not expose the unauthenticated backend publicly.
- **Prompt-Based Injection Defense Limits**: Retrieved chunks are isolated in escaped `<UNTRUSTED_SOURCE>` tags with explicit system instructions, which mitigates direct prompt injection but is not a cryptographic guarantee against all adversarial text.
- **Structural vs. Semantic Citation Verification**: Phase 2 verifies that every citation references an existing chunk retrieved in the active workspace and resolves titles/pages strictly from PostgreSQL. Semantic entailment checking is deferred to Phase 3.
- **Exact Cosine Baseline**: `document_chunks` uses exact `pgvector` cosine distance (`1 - cosine_distance`), which is accurate and fast (~28–32 ms) at portfolio scale; HNSW/IVFFlat approximate indexes are deferred until dataset size justifies them.
