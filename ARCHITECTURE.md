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

### 3.4 Retrieval & Generation Services (Phases 2 & 3 Implemented)
- **Chunking & Indexing (`chunking/`, `indexing/`)**:
  - `DocumentChunkingService` wraps LlamaIndex `SentenceSplitter` with the `BAAI/bge-small-en-v1.5` Hugging Face tokenizer (`CHUNK_SIZE_TOKENS=480`, `CHUNK_OVERLAP_TOKENS=64`) over `DocumentSegment` boundaries, mapping chunk character spans to exact `page_numbers` and deterministic SHA-256 content hashes.
  - `IndexingService` populates both `vector(384)` embeddings and weighted `search_tsv` (`simple` weight A/D for identifiers/revisions + `english` weight B/C for metadata/body), tracks `indexing_status` (`NOT_INDEXED | QUEUED | INDEXING | INDEXED | FAILED`) independently from Phase 1 extraction status, skips unchanged content digests, and preserves prior valid chunks on failure.
- **Embeddings (`embeddings/`)**:
  - `EmbeddingProvider` interface implemented by singleton CPU `BGEEmbeddingProvider` (`BAAI/bge-small-en-v1.5`, **384 dimensions**, L2-normalized, BGE query prefix `"Represent this sentence for searching relevant passages: "`, configurable `EMBEDDING_BATCH_SIZE=16`), exposed to LlamaIndex via `CipherLlamaIndexEmbedding` without double-loading weights.
- **Vector + Keyword Persistence**:
  - Canonical `document_chunks` table managed via SQLAlchemy + Alembic (`0002_phase2_rag`, `0003_phase3_advanced_rag`) with `vector(384)` embeddings, weighted `search_tsv` + GIN index, chunking/embedding versions, and metadata snapshots—avoiding redundant LlamaIndex `PGVectorStore` `data_*` tables.
- **Interchangeable Retrieval Strategies (`retrieval/`)**:
  - `SemanticRetrievalService` and `CipherLlamaIndexRetriever` (`BaseRetriever`) support 5 selectable modes over PostgreSQL:
    1. `keyword`: Parameterized PostgreSQL FTS (`websearch_to_tsquery` + `OR` token expansion + `ts_rank_cd`) with normalized exact-identifier boosting.
    2. `vector`: Phase 2 exact `pgvector` cosine similarity baseline (`1 - cosine_distance`) preserved cleanly.
    3. `metadata_filtered`: Explicit user filters (`doc_type`, `doc_identifier`, `organization`, `vendor_name`, `manufacturer`, `revision_number`, effective/expiration date ranges, `compliance_status`) plus optional deterministic query-analyzer inferred hints (`apply_inferred_filters=False` on unfiltered strategies so uncertain inference never silently excludes evidence).
    4. `hybrid_rrf`: Dual-channel candidate generation (`keyword_candidates=20`, `vector_candidates=20`) fused via 1-based Reciprocal Rank Fusion (`k=60`) with deterministic tie-breaking.
    5. `hybrid_rerank`: Lazy CPU singleton `BGECrossEncoderReranker` (`BAAI/bge-reranker-base`, `RERANKER_CANDIDATE_COUNT=15`, `batch_size=4`, `max_length=512`), gracefully falling back to `hybrid_rrf` with explicit `rerank_fallback_used=True` on failure.
- **LLM Abstraction (`llm/`)**:
  - `LLMProvider` interface returning validated Pydantic outputs + latency + token usage (`GeminiProvider`, `OllamaProvider`, `MockLLMProvider`).
- **Context Selection, Claim-Level Citation Verification & Observability (`rag/`)**:
  - `ContextSelector` enforces `RAG_MAX_CONTEXT_TOKENS=2200`, suppresses high-overlap near-duplicates strictly within the **same** document (`RAG_DEDUP_SIMILARITY_THRESHOLD=0.90`) while preserving conflicting chunks across distinct documents, expands adjacent segment neighbors when budget allows, and records excluded candidates.
  - `CitationVerifier` pairs Stage 1 structural DB/workspace validation with Stage 2 deterministic numeric/date/identifier consistency checks and bounded LLM semantic verification (`supported | partially_supported | unsupported | contradicted | insufficient_evidence | verification_unavailable`). Triggers at most 1 bounded correction pass (`RAG_MAX_CORRECTION_ATTEMPTS=1`) preserving `original_answer` and initial verification outcomes.
  - Every retrieval and QA turn logs a structured `RetrievalTrace` (`retrieval_traces` table) recording stage latencies, candidate counts, filters, model versions, ranking transitions, and fallbacks.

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
| `messages` | Messages | `conversation_id`, `role`, content, structured response JSONB, `verification_summary`, `original_answer`, latency_ms, token usage |
| `citations` | Citations | `message_id`, `document_id`, `segment_id`, `chunk_id`, `page_number`, quote, `verification_status`, `claim_text`, `semantic_status`, `semantic_explanation`, `deterministic_checks` |
| `retrieval_traces` | Retrieval Observability (Phase 3) | `workspace_id`, `message_id`, `strategy`, `applied_filters`, `inferred_filters`, `stage_latencies`, `candidate_counts`, `model_versions`, `ranking_comparison`, `excluded_candidates`, `fallback_used` |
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
| **Hybrid Fusion & Reranking** | RRF (`k=60`) + lazy CPU `BAAI/bge-reranker-base` (`15` candidates, `batch_size=4`) with RRF fallback | Raw FTS and cosine similarity live on incomparable scales; RRF fuses ranks deterministically. CPU cross-encoder improves MRR (`0.8983 -> 0.9896`) at ~5–7.5 s CPU latency overhead (`~1.61 GiB` peak RSS alongside embeddings); latency-sensitive calls can select `hybrid_rrf` (`~68 ms`) or lower `rerank_candidates=10`. |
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
