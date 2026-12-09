# Backend

FastAPI modular monolith service implementing Phase 1 (Document Intelligence Pipeline) and Phase 2 (Core RAG).

## Structure

- `app/core/`: Settings, structured JSON logging, SQLAlchemy 2.0 engine/session, custom exceptions.
- `app/models/`: Typed SQLAlchemy 2.0 ORM models (`workspaces`, `documents`, `document_pages`, `document_segments`, `document_metadata`, `document_chunks`, `conversations`, `messages`, `citations`, `processing_jobs`, `ocr_results`, `compliance_rules`, `compliance_findings`, `evaluation_runs`, `evaluation_results`).
- `app/schemas/`: Pydantic v2 request/response, provenance, and RAG schemas.
- `app/repositories/`: Workspace-scoped database access layer (`ChunkRepository`, `RAGQueryRepository`, etc.).
- `app/services/`: `ingestion/`, `extraction/`, `ocr/`, `segmentation/`, `classification/`, `metadata/`, `compliance/`, `chunking/`, `embeddings/`, `indexing/`, `retrieval/`, `llm/`, `rag/`, `pipeline/`, `benchmark/`.
- `app/workers/`: `BoundedJobWorker` (`ThreadPoolExecutor` + startup recovery for extraction and indexing jobs).
- `app/api/v1/`: Versioned REST endpoints.
- `alembic/`: Database schema migrations (`0001_phase1_initial`, `0002_phase2_rag`).
- `tests/`: Unit and PostgreSQL + `pgvector` integration tests.
