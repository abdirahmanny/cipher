# ARCHITECTURE.md — Cipher System Architecture

**Cipher** is a modular-monolith AI Document Intelligence & Compliance Platform inspired by pharmaceutical regulatory document extraction, OCR benchmarking, metadata extraction, classification, compliance validation, and evidence-grounded RAG.

---

## 1. Architectural Principles

1. **Modular Monolith**: Single FastAPI backend and single Next.js frontend with clean internal service boundaries (`api -> services -> repositories -> models`). Avoid premature microservices.
2. **Zero-Cost Reproducibility ($0)**: Every core workflow runs locally via Docker Compose or local Python/Node runtimes with open-source models and free-tier-safe external options.
3. **Deterministic First, AI Where Measurable**: Prefer deterministic regex/rule engines for metadata extraction and compliance checks; use LLMs only behind validated Pydantic contracts where deterministic approaches fall short.
4. **Evidence Grounding & Citation Integrity**: Separate *citation existence* (valid doc/page/workspace/chunk) from *semantic support* (whether the passage supports the claim). Never hallucinate missing metadata.
5. **Security by Isolation**: Enforce workspace-scoped authorization *before* retrieved passages enter LLM context or prompt assembly. Treat retrieved text as untrusted data.

---

## 2. System Context & Layer Overview

```
+-------------------------------------------------------------------+
|                     Presentation Layer (Next.js)                  |
|  Overview | Document Library | Intelligence Workspace | Compliance  |
|  AI Evaluation Lab | Processing Monitor | PDF.js Citation Viewer  |
+---------------------------------+---------------------------------+
                                  | REST / JSON (Auth Token)
                                  v
+-------------------------------------------------------------------+
|                     Application Layer (FastAPI)                   |
|  Auth & Workspace Guard | Request Validation | Job Orchestration  |
|  Document API | Query/RAG API | Compliance API | Evaluation API   |
+----------------+----------------------------------+---------------+
                 |                                  |
                 v                                  v
+----------------------------------+  +-----------------------------+
|  Document Intelligence Layer     |  | Retrieval & Generation Layer|
|  1. File Validation & SHA-256    |  | 1. Query Validation         |
|  2. PyMuPDF / pdfplumber Extract |  | 2. Workspace & Meta Filter  |
|  3. Page-Level OCR Routing       |  | 3. pgvector + Postgres FTS  |
|     (Tesseract|PaddleOCR|EasyOCR)|  | 4. Reciprocal Rank Fusion   |
|  4. Bundled PDF Splitting        |  | 5. BGE Cross-Encoder Rerank |
|  5. Classification & Metadata    |  | 6. LLM Adapter (Gemini/Local|
|  6. Deterministic Compliance     |  | 7. Citation Verification    |
|  7. Structure-Aware Chunking     |  +--------------+--------------+
|  8. BGE-small-en-v1.5 Embeddings |                 |
+----------------+-----------------+                 |
                 |                                   |
                 v                                   v
+-------------------------------------------------------------------+
|                  Persistence & Storage Layer                      |
|  PostgreSQL 16 + pgvector (384-dim) + GIN Full-Text Search        |
|  Local Private Object Storage (or Supabase Free Tier Alternative) |
+-------------------------------------------------------------------+
|                  Evaluation & Observability Layer                 |
|  OCR Benchmarks (CER/WER) | Retrieval Metrics | Ragas (Local/Free)|
|  Compliance P/R/F1 | Structured JSON Logs | Reproducible Reports  |
+-------------------------------------------------------------------+
```

---

## 3. Approved Technology Stack & Service Boundaries

### 3.1 Presentation Layer (`frontend/`)
- **Framework**: Next.js (App Router), React, TypeScript
- **UI & Styling**: Tailwind CSS, `shadcn/ui`
- **Charts**: Recharts (OCR, retrieval, RAG, and compliance benchmarks)
- **PDF Viewing**: `pdfjs-dist` (dynamically loaded with `ssr: false` and explicit `.mjs` worker configuration to avoid Next.js SSR `DOMMatrix` errors)

### 3.2 Application & Worker Layer (`backend/app/`)
- **API**: FastAPI + Pydantic v2
- **Local Background Processing**: Bounded local worker queue (`asyncio` + bounded `ThreadPoolExecutor` / `max_workers=1..2`) backed by persistent `processing_jobs` records in PostgreSQL (no Redis/Celery in Phase 0–5).
- **Logging**: Python structured logging (`logging` with JSON formatter, correlation/job IDs, stage timings, token usage when returned by provider).

### 3.3 Document Intelligence Services (`backend/app/services/`)
- `ingestion/`: File extension/MIME/`%PDF-` magic-byte/PyMuPDF structural validation, size caps, SHA-256 workspace-scoped deduplication, UUID-keyed private file storage (`LocalStorageBackend`), and persistent `processing_jobs` creation.
- `extraction/`: Per-page digital text usability detection via PyMuPDF (`fitz`) (`OCR_PAGE_TEXT_MIN_CHARS`, `OCR_PAGE_MIN_WORDS`, `OCR_MAX_GARBLED_RATIO`) + blank-page short-circuiting; layout-aware text and table extraction via `pdfplumber`; bounding box and page number preservation.
- `ocr/`: Selective OpenCV image preprocessing (grayscale, skew-gated deskewing for `0.5° < |angle| < 15°`, noise-gated bilateral denoising, dynamic-range/unevenness-gated adaptive thresholding) + interchangeable `OCREngine` adapter interface for:
  - `TesseractAdapter` (lightweight CPU baseline)
  - `PaddleOCRAdapter` (high-accuracy structured OCR, lazy-loaded)
  - `EasyOCRAdapter` (PyTorch comparative OCR, lazy-loaded, `canvas_size=1600, mag_ratio=1.0` CPU memory cap)
  - *Policy*: Load and run **only one** configured primary engine during normal ingestion (with optional fallback); run multi-engine benchmarks sequentially in isolated `spawn` subprocesses so PaddlePaddle and PyTorch C++ memory heaps are reclaimed by the OS between engines.
- `segmentation/` & `classification/`: Bundled PDF boundary detection (page-number resets, top-zone document headings, identifier transitions, cover metadata blocks, and explicit continuation-page guards), rule-based classification across `supplier_data_form`, `vendor_certificate`, `certificate_of_analysis`, `compliance_form`, `manufacturing_record`, `unknown`, and automatic `needs_review` flagging on ambiguous boundaries or low-confidence/narrow-margin classifications.
- `metadata/`: Deterministic regex & structural field extraction (`title`, `doc_identifier`, `organization`, `vendor_name`, `manufacturer`, `doc_type`, `revision_number`, `effective_date`, `expiration_date`, `review_date`, `approval_info`) with Pydantic `ExtractedFieldSchema` provenance (`source_page`, `supporting_text`, `extraction_method`, `validation_status`, cross-page `conflicts`) and strict non-guessing date parsing. Never invents missing fields.
- `compliance/`: Deterministic rule engine evaluating `MISSING_REQUIRED_METADATA`, `INVALID_DATE_FORMAT`, `EXPIRED_DOCUMENT`, `OVERDUE_REVIEW` (configurable demonstration policy defaulting to `demo_max_document_age_years=3`), `MISSING_APPROVAL_INFO`, `DATE_INCONSISTENCY`, `INCONSISTENT_IDENTIFIERS`, `CONFLICTING_METADATA`, and `AMBIGUOUS_SEGMENT_OR_CLASSIFICATION`. Supports `OPEN`/`APPROVED`/`REJECTED`/`CORRECTED` human review and explicitly disclaims legal authority.
- `benchmark/`: Reproducible sequential OCR benchmarking computing CER, WER, latency, and failure rate (and explicitly reporting layout recovery as unavailable unless layout ground truth exists).

### 3.4 Retrieval & Generation Services (Phase 2 Implemented; Hybrid/Rerank Planned Phase 3)
- **Chunking & Indexing (`chunking/`, `indexing/`)**:
  - `DocumentChunkingService` wraps LlamaIndex `SentenceSplitter` with the `BAAI/bge-small-en-v1.5` Hugging Face tokenizer (`CHUNK_SIZE_TOKENS=480`, `CHUNK_OVERLAP_TOKENS=64`) over `DocumentSegment` boundaries, mapping chunk character spans to exact `page_numbers` and deterministic SHA-256 content hashes.
  - `IndexingService` tracks `indexing_status` (`NOT_INDEXED | QUEUED | INDEXING | INDEXED | FAILED`) independently from Phase 1 extraction status, skips unchanged content digests, generates all embeddings before atomic DB replacement, and preserves prior valid chunks on failure.
- **Embeddings (`embeddings/`)**:
  - `EmbeddingProvider` interface implemented by singleton CPU `BGEEmbeddingProvider` (`BAAI/bge-small-en-v1.5`, **384 dimensions**, L2-normalized, BGE query prefix `"Represent this sentence for searching relevant passages: "`, configurable `EMBEDDING_BATCH_SIZE=16`), exposed to LlamaIndex via `CipherLlamaIndexEmbedding` without double-loading weights.
- **Vector + Keyword Persistence**:
  - Canonical `document_chunks` table managed via SQLAlchemy + Alembic (`0002_phase2_rag`) with `vector(384)` embeddings, `search_tsv` (`tsvector` + GIN index ready for Phase 3), chunking/embedding versions, and metadata snapshots—avoiding redundant LlamaIndex `PGVectorStore` `data_*` tables.
- **Semantic Retrieval (`retrieval/`)**:
  - Phase 2 implements exact `pgvector` cosine similarity search (`similarity_score = 1 - cosine_distance`) pre-filtered by `workspace_id`, `indexing_status == 'INDEXED'`, and optional document/metadata filters, wrapped in `CipherLlamaIndexRetriever` (`BaseRetriever`).
  - *Phase 3 (Deferred)*: Keyword FTS (`websearch_to_tsquery` / `ts_rank_cd`), Reciprocal Rank Fusion (RRF), and cross-encoder reranking via `BAAI/bge-reranker-base`.
- **LLM Abstraction (`llm/`)**:
  - `LLMProvider` interface returning validated Pydantic outputs + latency + token usage:
    - `GeminiProvider`: Free-tier Google AI Studio API (`google-genai`), request timeouts, bounded retries on `429`/transient errors, zero confidential data policy.
    - `OllamaProvider`: Optional local HTTP adapter (`OLLAMA_BASE_URL/api/chat`), no auto-pulling of models.
    - `MockLLMProvider`: Deterministic test-only adapter (never substituted silently when real providers are unconfigured).
- **Evidence-Grounded QA & Structural Citation Verification (`rag/`)**:
  - `RAGService` assembles retrieved chunks into escaped `<UNTRUSTED_SOURCE>` blocks within `RAG_MAX_CONTEXT_TOKENS=2200` using LlamaIndex `PromptTemplate`, short-circuits on insufficient evidence, validates citations strictly against retrieved workspace chunks (rejecting hallucinated/cross-workspace chunk IDs and resolving titles/pages from PostgreSQL), and persists single-turn interactions in `conversations`, `messages`, and `citations`.
  - *Phase 3 (Deferred)*: Semantic grounding / passage-support entailment checks.

---

## 4. Logical Data Model & Consolidation Strategy

All 17 logical entities from the project specification will be implemented in PostgreSQL via SQLAlchemy + Alembic, consolidating tightly coupled 1:1 or low-cardinality data where appropriate:

| Table (Physical) | Logical Entities Covered | Key Design Notes |
|---|---|---|
| `users` | Users | Local auth hash (or Supabase Auth subject ID), role, timestamps |
| `workspaces` | Workspaces | Multi-tenant / project boundary; `workspace_members` for RBAC |
| `documents` | Documents | `sha256_hash`, storage URI, filename, size, page_count, status |
| `document_pages` | Document Pages | `document_id`, `page_number`, extracted text, quality score, `ocr_used` |
| `document_segments` | Document Segments | Logical sub-documents split from bundled PDFs (`start_page`, `end_page`, `doc_type`) |
| `document_metadata` | Document Metadata | Extracted fields (`vendor_name`, `manufacturer`, `doc_identifier`, dates, `extraction_method`, `validation_status`, `source_evidence` JSONB) |
| `document_chunks` | Document Chunks | `segment_id`, `page_number`, text, `tsvector` (FTS), `embedding vector(384)`, `embedding_model`, `embedding_version` |
| `processing_jobs` | Processing Jobs | Stage (`INGEST`, `EXTRACT`, `OCR`, `SPLIT`, `CLASSIFY`, `COMPLIANCE`, `INDEX`), status, retry count, error trace |
| `ocr_results` | OCR Results | Engine name (`tesseract`/`paddleocr`/`easyocr`), raw text, confidence, latency_ms, benchmark CER/WER |
| `compliance_rules` | Compliance Rules | Configurable rule key, parameters JSONB (e.g., `max_age_years`), severity, enabled flag |
| `compliance_findings` | Compliance Findings | `rule_id`, `document_id`, `segment_id`, `page_number`, evidence snippet, severity, explanation, `review_status` (`OPEN`/`APPROVED`/`REJECTED`/`CORRECTED`), reviewer notes |
| `conversations` | Conversations | `workspace_id`, `user_id`, title, metadata filters JSONB |
| `messages` | Messages | `conversation_id`, `role`, content, structured response JSONB, insufficient_evidence flag, latency_ms, token usage |
| `citations` | Citations | `message_id`, `document_id`, `segment_id`, `chunk_id`, `page_number`, quote, `verification_status` |
| `evaluation_runs` | Evaluation Runs | Suite (`ocr`/`retrieval`/`rag`/`compliance`), config snapshot JSONB, dataset version |
| `evaluation_results` | Evaluation Results | Per-item and aggregate metrics (CER, WER, Recall@K, MRR, nDCG, Ragas metrics, P/R/F1) |
| `audit_logs` | Audit Logs | `user_id`, `workspace_id`, action, target_type, target_id, details JSONB, timestamp |

*Consolidation Note*: Rather than creating separate tables for document-level vs. segment-level metadata or separate tables for vector vs. FTS chunks, `document_metadata` attaches to `document_segments` (with a default 1-segment fallback for single-document PDFs), and `document_chunks` stores both `embedding` and `tsvector` in one row so hybrid queries stay transactional and atomic.

---

## 5. Key Architectural Decisions & Trade-Offs

| Decision | Chosen Approach | Trade-Off / Rationale |
|---|---|---|
| **Architecture Style** | Modular Monolith (FastAPI + Next.js) | Avoids network serialization, service discovery, and deployment complexity while preserving clean module interfaces. |
| **Background Jobs** | Persistent DB job table + bounded Python executor | Zero-cost and Redis-free. **Limitation**: In-flight jobs terminate on process crash/restart (mitigated by startup state recovery marking orphaned `RUNNING` jobs as `FAILED`/`RETRY_ELIGIBLE`) and cannot scale horizontally across multiple nodes. |
| **OCR Strategy** | Single active engine in prod; sequential multi-engine in benchmarks | Loading Tesseract, PaddleOCR, and EasyOCR simultaneously requires ~3–5 GB+ RAM and risks PyTorch/Paddle runtime conflicts. Sequential benchmark loading keeps memory bounded. |
| **Vector Store** | PostgreSQL + `pgvector` + Postgres FTS | Eliminates separate vector DB (Qdrant/Pinecone/Weaviate), enables ACID metadata filtering + hybrid search in one DB. |
| **Python Runtime** | Python 3.11 (recommended) / Docker Linux | Python 3.11 provides mature binary wheels for `paddlepaddle`, `torch`, `easyocr`, `pymupdf`, and `sentence-transformers` without NumPy 2.x/C++ build breakage on Windows. |
| **Workspace vs. OneDrive** | Keep runtime artifacts (`.venv`, `node_modules`, DB volumes, HF cache) outside OneDrive | OneDrive file-syncing causes file-lock `EPERM`/`EBUSY` errors and excessive sync traffic. |
| **LLM Judge in Ragas** | Rate-limited Gemini Free Tier or local Ollama + local HF embeddings | Prevents Ragas from silently attempting paid OpenAI calls. Documented limitation: LLM-as-a-judge exhibits variance and verbosity/position bias and must be paired with deterministic citation/retrieval checks. |

---

## 6. Deferred Production-Scale Improvements

The following technologies are explicitly **excluded** from the current build to preserve zero-cost simplicity and are documented as future scale triggers:

1. **Redis + Celery / Dramatiq**: Justified when ingestion volume exceeds single-node CPU capacity (>100 concurrent documents) or requires multi-worker horizontal scaling and guaranteed broker persistence across API restarts.
2. **Dedicated GPU Inference Infrastructure**: Justified when document throughput requires sub-second cross-encoder reranking or PaddleOCR/EasyOCR batching over thousands of scanned pages per hour.
3. **Managed Vector Database (e.g., Qdrant, Pinecone, Milvus)**: Justified when chunk counts exceed ~5–10M vectors where `pgvector` HNSW index memory exceeds single-instance Postgres RAM.
4. **Cloud Object Storage at Scale (S3 / GCS / R2)**: Justified when total PDF assets exceed local disk or Supabase Free Tier's 1 GB storage quota.
5. **Langfuse / OpenTelemetry Stack**: Justified in multi-user production when distributed trace aggregation across multiple services is required.
6. **Kubernetes & Horizontal Load Balancing**: Justified for high-availability SLAs and autoscaling microservices.
7. **Distributed Microservices**: Justified when OCR workers, RAG query services, and compliance services need independent deployment lifecycles or hardware tiers (GPU vs. CPU).
8. **Commercial LLM Providers**: Justified when strict data residency/DPA guarantees (no training on inputs) and high RPM/TPM SLAs are required.
9. **LangGraph**: Justified only if workflows evolve into genuinely cyclic, multi-actor stateful agent graphs rather than deterministic pipelines + single-turn/conversational RAG.
