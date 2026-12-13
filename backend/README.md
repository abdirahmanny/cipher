# Backend

FastAPI modular monolith service implementing Phase 1 (Document Intelligence Pipeline), Phase 2 (Core RAG), Phase 3 (Hybrid Retrieval, Reranking, Semantic Citation Verification, and Benchmarking), Phase 4 (Local Authentication, Server-Managed Sessions, RBAC, and Audit Logging), and Phase 5 (HNSW Indexing, Adaptive Retrieval, Bounded Caching, Hardening & Expanded Evaluation).

## Structure

- `app/core/`: Settings, structured JSON logging, SQLAlchemy 2.0 engine/session, Argon2id & opaque session/CSRF helpers (`security.py`), centralized permission matrix (`permissions.py`), and custom exceptions (`exceptions.py`).
- `app/models/`: Typed SQLAlchemy 2.0 ORM models (`users`, `auth_sessions`, `workspace_memberships`, `workspace_invitations`, `audit_events`, `workspaces`, `documents`, `document_pages`, `document_segments`, `document_metadata`, `document_chunks`, `conversations`, `messages`, `citations`, `retrieval_traces`, `processing_jobs`, `ocr_results`, `compliance_rules`, `compliance_findings`, `evaluation_runs`, `evaluation_results`).
- `app/schemas/`: Pydantic v2 request/response, auth/RBAC/audit, provenance, retrieval trace, and comparative evaluation schemas.
- `app/repositories/`: Workspace-scoped database access layer (`AuthRepository`, `AuditRepository`, `DocumentRepository`, `ChunkRepository` vector + FTS keyword + metadata filters, `RAGQueryRepository`, `EvaluationRepository`).
- `app/services/`: `auth/`, `ingestion/`, `extraction/`, `ocr/`, `segmentation/`, `classification/`, `metadata/`, `compliance/`, `chunking/`, `embeddings/`, `indexing/`, `retrieval/` (`query_analyzer`, `rrf`, `reranker`, unified `SemanticRetrievalService`), `llm/`, `rag/` (`context_selector`, `citation_verifier`, `RAGService`), `pipeline/`, `benchmark/` (`rag_evaluation`, `comparative_evaluation`).
- `app/workers/`: `BoundedJobWorker` (`ThreadPoolExecutor` + startup recovery for extraction and indexing jobs).
- `app/api/`: Shared cookie/CSRF/RBAC dependencies (`deps.py`) and versioned REST routers (`v1/auth.py`, `v1/workspaces.py`, `v1/documents.py`, `v1/jobs.py`, `v1/rag.py`, `v1/compliance.py`, `v1/benchmarks.py`, `v1/evaluations.py`, `v1/observability.py`, `v1/health.py`).
- `alembic/`: Database schema migrations (`0001_phase1_initial` through `0005_phase5_hnsw_and_indexes`).
- `tests/`: 54 unit and PostgreSQL 16 + `pgvector` integration tests across Phases 1–5.

## Key Commands

```bash
# Run migrations
docker compose exec backend alembic upgrade head

# Seed isolated synthetic Phase 4 demo workspace & roles
docker compose exec backend python /app/scripts/seed_phase4_demo.py

# Run Ruff lint checks & full Phase 1-4 pytest suite
docker compose exec backend ruff check app tests
docker compose exec -e TEST_DATABASE_URL=postgresql+psycopg://cipher_user:cipher_local_dev@postgres:5432/cipher_test backend pytest -v

# Run comparative 5-strategy retrieval benchmark, ablations & budgeted Gemini evaluation
docker compose exec backend python /app/scripts/run_phase3_benchmarks.py
```
