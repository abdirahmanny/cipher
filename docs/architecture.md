# Cipher System Architecture — Cipher Core vs. Cipher Live

Cipher is engineered as two complementary experiences backed by a single modular codebase and strict `$0` operational cost constraint.

## Dual-Mode System Diagram

```mermaid
flowchart LR
  subgraph CORE["Cipher Core (Private Local Docker Compose · $0)"]
    direction TB
    UI["Next.js 15 App Router UI<br/>PDF.js · Recharts · TS Strict"]
    AUTH["Argon2id + HttpOnly Sessions<br/>CSRF + Owner/Analyst/Viewer RBAC"]
    API["FastAPI Modular Monolith<br/>api/ services/ repositories/ models/ schemas/"]
    INGEST["Ingestion + PyMuPDF + OCR<br/>Tesseract · PaddleOCR · EasyOCR"]
    RAG["LlamaIndex Chunking (480 tok)<br/>BGE-small-en-v1.5 · BGE-reranker-base<br/>Claim Verifier · Gemini / Ollama / MockLLM"]
    DB["PostgreSQL 16 + pgvector<br/>21 tables · HNSW + GIN FTS · audit_events"]
    UI --> AUTH --> API
    API --> INGEST --> DB
    API --> RAG --> DB
  end

  EXPORT["scripts/export_public_demo.py<br/>Allowlist Validation + PII/Secret Scrubbing"]

  subgraph LIVE["Cipher Live (Public Vercel Hobby Tier · $0)"]
    direction TB
    CDN["Vercel Edge CDN<br/>NEXT_PUBLIC_APP_MODE=live"]
    FIXTURES["Sanitized JSON + PDF Fixtures<br/>9 Synthetic PDFs (~0.9 MB Total)"]
    DEMO_UI["Interactive Public Showcase (/demo/*)<br/>Overview · PDF Explorer · Hybrid Traces · Eval Lab"]
    CDN --> FIXTURES --> DEMO_UI
  end

  DB --> EXPORT --> FIXTURES
```

## Architectural Trade-Offs

1. **Modular Monolith vs. Microservices**: FastAPI + `BoundedJobWorker` handles PDF extraction, OCR, embedding generation, and RAG within one container and one PostgreSQL instance (`$0`, single deployment unit, `EXPLAIN ANALYZE` observability), avoiding Redis/Celery operational overhead.
2. **Dual Deployment Split (`Core` vs. `Live`)**: Measured Docker backend RAM (`1.154 GiB` post-load RSS; up to `4.15 GiB` during sequential PaddleOCR benchmarks) and container disk footprint (`~4.12 GB`) exceed zero-card free container limits on Render/Railway (`500–512 MB` RAM). Freezing verified outputs via `scripts/export_public_demo.py` preserves Cipher Core fidelity while deploying a sub-1 MB interactive Next.js frontend publicly at `$0/mo` on Vercel Hobby.
3. **Hybrid Retrieval (`FTS + pgvector + RRF + BGE Rerank`)**: Dense embeddings alone scored `0.2714` Recall@1 (`0.4366` MRR) on exact identifier queries; combining PostgreSQL weighted GIN FTS, pgvector cosine search, RRF (`k=60`), and `BAAI/bge-reranker-base` raised held-out Recall@5 to `1.0000` and MRR to `0.9964` across 166 held-out questions.
