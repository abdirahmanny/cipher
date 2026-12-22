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

## 2. System Context & Layer Overview (Phase 4)

```mermaid
flowchart LR
    UI["Next.js App Router (frontend:3000)\nOverview | Documents | PDF.js | Intelligence\nCompliance | Evaluation | Settings"]
    API["FastAPI Application (backend:8000)\nSession/CSRF Auth Guard -> Permission Matrix\nBoundedJobWorker & REST v1 Routers"]
    DI["Document Intelligence Services\nPyMuPDF + pdfplumber -> Tesseract/Paddle/EasyOCR\nSegmentation -> Classification -> Compliance"]
    RAG["Advanced RAG & Evaluation\nLlamaIndex Chunking -> BGE Embeddings\nKeyword FTS + pgvector -> RRF -> BGE Reranker\nContextSelector -> CitationVerifier -> Gemini/Ollama"]
    DB[("PostgreSQL 16 + pgvector\n21 Tables incl. auth_sessions,\nworkspace_memberships, audit_events,\ndocument_chunks (vector + GIN tsvector),\nretrieval_traces, evaluation_runs")]
    FS[("Local Private Storage\nUUID-keyed PDF objects\n+ HF/OCR Docker volumes")]

    UI -- "Same-Origin Proxy /api/v1/*\nHttpOnly cipher_session + X-CSRF-Token + X-Workspace-Id" --> API
    API --> DI
    API --> RAG
    DI --> DB
    DI --> FS
    RAG --> DB
```

---

## 3. Approved Technology Stack & Service Boundaries

### 3.1 Presentation Layer (`frontend/`)
- **Framework**: Next.js 15 (App Router, `standalone` Linux image / `.next` local build), React 19, Strict TypeScript
- **UI & State**: Tailwind CSS obsidian/violet palette (`#07070A` / `#101016` / `#7C3AED`), TanStack Query, Zod client validation, Lucide icons
- **Charts**: Recharts (`isAnimationActive={false}` deterministic bar & accuracy-vs-latency scatter charts)
- **PDF Viewing**: `pdfjs-dist` dynamically imported client-side with `public/pdf.worker.min.mjs` fetching authorization-protected `GET /api/v1/documents/{id}/file` via HttpOnly session cookies
- **Same-Origin Cookie & CSRF Proxy**: `next.config.ts` rewrites `/api/v1/:path*` to `BACKEND_INTERNAL_URL` (`http://backend:8000` in Compose) so `cipher_session` (`HttpOnly`, `SameSite=Lax`) and `cipher_csrf` work seamlessly on `localhost:3000` without `localStorage` tokens.

### 3.2 Authentication, RBAC & Audit Governance (Phase 4 Implemented)
- **Password Hashing & Rate Limiting (`app/core/security.py`)**: Argon2id via `argon2-cffi` + constant-time dummy verification on unknown emails; in-memory sliding-window login attempt limiter (`LOGIN_RATE_LIMIT_MAX_ATTEMPTS=10`, `LOGIN_RATE_LIMIT_WINDOW_SECONDS=300`, returning HTTP `429`).
- **Server-Managed Opaque Sessions (`auth_sessions`)**: Cryptographic random tokens (`secrets.token_urlsafe(32)`) stored only as SHA-256 hashes in PostgreSQL with `expires_at`, `revoked_at`, IP, User-Agent, and explicit revocation endpoints.
- **CSRF Double-Submit Validation**: Non-HttpOnly `cipher_csrf` cookie paired with mandatory constant-time `X-CSRF-Token` validation on authenticated `POST`, `PUT`, `PATCH`, and `DELETE` requests (`csrf_token` matches `auth_sessions.csrf_token_hash`).
- **Workspace Membership & Permission Matrix (`app/core/permissions.py`)**: Client-supplied `X-Workspace-Id` selects among **verified DB `workspace_memberships`** only (never grants access). Unauthorized workspace targets return `403 Forbidden`; valid members without the required permission fail server-side in `api/deps.py`:
  - **`owner`** (all 15 permissions): Workspace settings & metadata updates, member & role management (protected against removing the last owner), invitation token generation, audit history (`audit:read`), document upload/process/delete, compliance review & rule management (`compliance:manage_rules`), RAG query, retrieval traces (`trace:read`), benchmark & evaluation execution.
  - **`analyst`** (9 permissions): `workspace:read`, `document:read|upload|process`, `compliance:read|review`, `rag:query`, `trace:read`, `evaluation:read|run`. Blocked from `document:delete`, `compliance:manage_rules`, `workspace:update|manage_members`, `audit:read`.
  - **`viewer`** (5 permissions): `workspace:read`, `document:read`, `compliance:read`, `rag:query`, `evaluation:read`. Blocked from upload/process/delete, compliance updates, retrieval trace & original-draft inspection, evaluation runs, settings mutation, and audit logs.
- **Sanitized Audit Trail (`audit_events`)**: Persists authentication logins/failures/logouts, session revocations, workspace creation/updates, membership/role/invitation changes, document uploads/reprocesses/deletions, compliance finding/rule updates, and evaluation runs without storing plaintext passwords, secrets, session tokens, or document payloads.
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
- `segmentation/` & `classification/`: Bundled PDF boundary detection (page-number resets, top-zone document headings, identifier transitions, cover metadata blocks, and explicit continuation-page guards), rule-based classification across `supplier_data_form`, `vendor_certificate`, `certificate_of_analysis`, `certificate_of_compliance`, `compliance_form`, `manufacturing_record`, `technical_specification`, `safety_data_sheet`, `quality_agreement`, `audit_summary`, `stability_report`, `revision_notice`, `unknown`, and automatic `needs_review` flagging on ambiguous boundaries or low-confidence/narrow-margin classifications.
- `metadata/`: Deterministic regex & structural field extraction (`title`, `doc_identifier`, `organization`, `vendor_name`, `manufacturer`, `doc_type`, `revision_number`, `effective_date`, `expiration_date`, `review_date`, `approval_info`) with Pydantic `ExtractedFieldSchema` provenance (`source_page`, `supporting_text`, `extraction_method`, `validation_status`, cross-page `conflicts`) and strict non-guessing date parsing. Never invents missing fields.
- `compliance/`: Deterministic rule engine evaluating `MISSING_REQUIRED_METADATA`, `INVALID_DATE_FORMAT`, `EXPIRED_DOCUMENT`, `OVERDUE_REVIEW` (configurable demonstration policy defaulting to `demo_max_document_age_years=3`), `MISSING_APPROVAL_INFO`, `DATE_INCONSISTENCY`, `INCONSISTENT_IDENTIFIERS`, `CONFLICTING_METADATA`, and `AMBIGUOUS_SEGMENT_OR_CLASSIFICATION`. Supports `OPEN`/`APPROVED`/`REJECTED`/`CORRECTED` human review and explicitly disclaims legal authority.
- `benchmark/`: Reproducible sequential OCR benchmarking computing CER, WER, latency, and failure rate (and explicitly reporting layout recovery as unavailable unless layout ground truth exists).

### 3.4 Retrieval & Generation Services (Phases 2 & 3 Implemented)
- **Chunking & Indexing (`chunking/`, `indexing/`)**:
  - `DocumentChunkingService` wraps LlamaIndex `SentenceSplitter` with the `BAAI/bge-small-en-v1.5` Hugging Face tokenizer (`CHUNK_SIZE_TOKENS=480`, `CHUNK_OVERLAP_TOKENS=64`) over `DocumentSegment` boundaries, mapping chunk character spans to exact `page_numbers` and deterministic SHA-256 content hashes.
  - `IndexingService` populates both `vector(384)` embeddings and weighted `search_tsv` (`simple` weight A/D for identifiers/revisions + `english` weight B/C for metadata/body), tracks `indexing_status` (`NOT_INDEXED | QUEUED | INDEXING | INDEXED | FAILED`) independently from Phase 1 extraction status, skips unchanged content digests, and preserves prior valid chunks on failure.
- **Embeddings (`embeddings/`)**:
  - `EmbeddingProvider` interface implemented by singleton CPU `BGEEmbeddingProvider` (`BAAI/bge-small-en-v1.5`, **384 dimensions**, L2-normalized, BGE query prefix `"Represent this sentence for searching relevant passages: "`, configurable `EMBEDDING_BATCH_SIZE=16`), exposed to LlamaIndex via `CipherLlamaIndexEmbedding` without double-loading weights.
- **Vector + Keyword Persistence & HNSW Readiness**:
  - Canonical `document_chunks` table managed via SQLAlchemy + Alembic (`0002_phase2_rag`, `0003_phase3_advanced_rag`, `0005_phase5_hnsw_and_indexes`) with `vector(384)` embeddings, HNSW cosine index (`m=16, ef_construction=64`), workspace `doc_identifier` expression index, and weighted `search_tsv` + GIN index—avoiding redundant LlamaIndex `PGVectorStore` `data_*` tables. `VECTOR_SEARCH_USE_HNSW=false` remains default at `<10K` chunks per `EXPLAIN ANALYZE` (`4.072 ms` exact vs `6.129 ms` bitmap scan at `1,553` chunks).
- **Interchangeable Retrieval Strategies (`retrieval/`)**:
  - `SemanticRetrievalService` and `CipherLlamaIndexRetriever` (`BaseRetriever`) support 6 selectable modes over PostgreSQL:
    1. `keyword`: Parameterized PostgreSQL FTS (`websearch_to_tsquery` + `OR` token expansion + `ts_rank_cd`) with normalized exact-identifier boosting.
    2. `vector`: Phase 2 exact `pgvector` cosine similarity baseline (`1 - cosine_distance`) or HNSW ANN when enabled.
    3. `metadata_filtered`: Explicit user filters plus optional deterministic query-analyzer inferred hints (`apply_inferred_filters=False` on unfiltered strategies).
    4. `hybrid_rrf`: Dual-channel candidate generation (`keyword_candidates=20`, `vector_candidates=20`) fused via 1-based Reciprocal Rank Fusion (`k=60`).
    5. `hybrid_rerank`: Lazy CPU singleton `BGECrossEncoderReranker` (`BAAI/bge-reranker-base`, `CPU_TORCH_THREADS=4`, `RERANKER_BATCH_SIZE=8`, `RERANKER_MAX_LENGTH=384`), gracefully falling back to `hybrid_rrf`.
    6. `adaptive`: Executes `hybrid_rrf` and selectively routes ambiguous, comparative, or narrow-margin queries (`RERANKER_ADAPTIVE_MARGIN_THRESHOLD=0.0025`) through cross-encoder reranking while bypassing single-ID `keyword_rank == 1` exact hits.
- **Bounded In-Process Caching & Telemetry (`app/core/cache.py`, `app/core/metrics.py`)**:
  - Workspace-isolated `CipherCacheRegistry` (`query_embeddings`, `retrieval_results`, `dashboard_summaries`) invalidating per-workspace epochs atomically on mutations; `TelemetryCollector` exposes `/health/ready` and permission-protected `/api/v1/observability/metrics` (JSON & Prometheus).
- **LLM Abstraction (`llm/`)**:
  - `LLMProvider` interface returning validated Pydantic outputs + latency + token usage (`GeminiProvider`, `OllamaProvider`, `MockLLMProvider`).
- **Context Selection, Claim-Level Citation Verification & Observability (`rag/`)**:
  - `ContextSelector` enforces `RAG_MAX_CONTEXT_TOKENS=2800`, suppresses high-overlap near-duplicates strictly within the **same** document (`RAG_DEDUP_SIMILARITY_THRESHOLD=0.90`) while preserving conflicting chunks across distinct documents, expands adjacent segment neighbors when budget allows, and records excluded candidates.
  - `CitationVerifier` pairs Stage 1 structural DB/workspace validation with Stage 2 deterministic numeric/date/identifier consistency checks and bounded LLM semantic verification (`supported | partially_supported | unsupported | contradicted | insufficient_evidence | verification_unavailable`). Triggers at most 1 bounded correction pass (`RAG_MAX_CORRECTION_ATTEMPTS=1`) preserving `original_answer` and initial verification outcomes.
  - Every retrieval and QA turn logs a structured `RetrievalTrace` (`retrieval_traces` table) recording stage latencies, candidate counts, filters, model versions, ranking transitions, and fallbacks.

---

## 4. Logical Data Model & Consolidation Strategy (21 Physical Tables)

All core entities are persisted in PostgreSQL via SQLAlchemy 2.0 + Alembic (`0001_phase1_initial` through `0005_phase5_hnsw_and_indexes`):

| Table (Physical) | Logical Entities Covered | Key Design Notes |
|---|---|---|
| `users` | Users | Argon2id password hash, `display_name`, `is_active`, timestamps |
| `auth_sessions` | Auth Sessions (Phase 4) | SHA-256 `token_hash` & `csrf_token_hash`, `expires_at`, `revoked_at`, IP, User-Agent |
| `workspaces` | Workspaces | Tenant boundary; access controlled exclusively via `workspace_memberships` |
| `workspace_memberships` | RBAC Memberships (Phase 4) | Unique `(workspace_id, user_id)`, `role` (`owner`/`analyst`/`viewer`) |
| `workspace_invitations` | Local Invitations (Phase 4) | Single-use SHA-256 `token_hash`, target `email`, `role`, `expires_at`, `accepted_at` |
| `audit_events` | Sanitized Audit Trail (Phase 4) | `actor_user_id`, `actor_email`, `workspace_id`, `action`, `resource_type`, `resource_id`, `outcome`, sanitized JSONB `details` |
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
| **Hybrid Fusion & Reranking** | RRF (`k=60`) + lazy CPU `BAAI/bge-reranker-base` (`batch=8`, `max_len=384`) or `adaptive` routing with RRF fallback | Raw FTS and cosine similarity live on incomparable scales; RRF fuses ranks deterministically. CPU cross-encoder pushes held-out MRR to `0.9964` at ~`3.31 s` mean latency (`1,382 MiB` post-load backend RSS); `adaptive` cuts mean latency to `1.95 s` (`0.9726` MRR) and `hybrid_rrf` runs in `~206 ms`. |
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
