# Backend

FastAPI modular monolith service implementing Phase 1 (Document Intelligence Pipeline).

## Structure

- `app/core/`: Settings, structured JSON logging, SQLAlchemy 2.0 engine/session, custom exceptions.
- `app/models/`: Typed SQLAlchemy 2.0 ORM models (`workspaces`, `documents`, `document_pages`, `document_segments`, `document_metadata`, `processing_jobs`, `ocr_results`, `compliance_rules`, `compliance_findings`, `evaluation_runs`, `evaluation_results`).
- `app/schemas/`: Pydantic v2 request/response and provenance schemas.
- `app/repositories/`: Workspace-scoped database access layer.
- `app/services/`: `ingestion/`, `extraction/`, `ocr/`, `segmentation/`, `classification/`, `metadata/`, `compliance/`, `pipeline/`, `benchmark/`.
- `app/workers/`: `BoundedJobWorker` (`ThreadPoolExecutor` + startup recovery).
- `app/api/v1/`: Versioned REST endpoints.
- `alembic/`: Database schema migrations.
- `tests/`: Unit and PostgreSQL integration tests.
