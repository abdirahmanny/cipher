# Cipher — AI Document Intelligence & Compliance Platform

> **Disclaimer**: Cipher is an independent portfolio project inspired by pharmaceutical regulatory document processing, OCR benchmarking, and RAG workflows explored during a Pfizer AI Engineering Externship. It is **not** an official Pfizer product, uses **zero** proprietary or confidential datasets, and makes **no** legally authoritative compliance determinations.

---

## Overview

**Cipher** is an end-to-end document intelligence, deterministic compliance validation, and evidence-grounded Retrieval-Augmented Generation (RAG) platform designed to operate strictly at **$0 monetary cost**.

### Planned Capabilities

- **Multi-Document PDF Ingestion & Splitting**: Ingest single or bundled regulatory PDFs, detect duplicates via SHA-256, preserve original files securely, and split bundled PDFs into logical child documents.
- **Intelligent Page-Level OCR Routing & Benchmarking**: Extract native digital text via `PyMuPDF` and tables via `pdfplumber`; route scanned/low-quality pages through OpenCV preprocessing and interchangeable adapters for **Tesseract**, **PaddleOCR**, and **EasyOCR**.
- **Classification & Structured Metadata Extraction**: Classify regulatory documents (Supplier Data Forms, Vendor Certificates, Certificates of Analysis, Compliance Forms, Manufacturing Records) and extract Pydantic-validated metadata with page-level source evidence.
- **Deterministic Compliance Rule Engine + Human Review**: Flag expired documents, configurable age-window violations (e.g., 3–4 year demo rule), missing metadata, inconsistent dates, and duplicates, with full human approval/rejection/correction workflows.
- **Hybrid RAG with Local Hugging Face Models**: Structure-aware chunking with LlamaIndex, local embeddings via `BAAI/bge-small-en-v1.5` (384-dim) stored in PostgreSQL + `pgvector`, combined with PostgreSQL Full-Text Search, Reciprocal Rank Fusion (RRF), and local cross-encoder reranking via `BAAI/bge-reranker-base`.
- **Provider-Agnostic Generation & Citation Verification**: Swappable `LLMProvider` interface supporting free-tier Google Gemini API and local Ollama fallback, paired with structural and semantic citation verification and PDF.js page navigation.
- **Quantitative AI Evaluation**: Reproducible benchmarks for OCR (CER/WER), Retrieval (Recall@K, Precision@K, MRR, nDCG), Generation (Ragas + deterministic checks), and Compliance (Precision, Recall, F1).

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Backend** | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Pytest |
| **AI & RAG** | Hugging Face (`BAAI/bge-small-en-v1.5`, `BAAI/bge-reranker-base`), Sentence Transformers, LlamaIndex, Gemini API (Free Tier), Ollama (Local), Ragas, scikit-learn |
| **Document & OCR** | PyMuPDF, pdfplumber, OpenCV, Tesseract, PaddleOCR, EasyOCR |
| **Database** | PostgreSQL 16 + `pgvector` + PostgreSQL Full-Text Search (optional Supabase Free Tier) |
| **Frontend** | Next.js (App Router), React, TypeScript, Tailwind CSS, `shadcn/ui`, Recharts, PDF.js |
| **Infrastructure** | Docker, Docker Compose, GitHub Actions (CI), optional Vercel Hobby (frontend-only preview) |

---

## Architecture Summary

Cipher uses a **modular monolith** architecture separating the Next.js presentation layer, FastAPI application layer, document intelligence services, hybrid retrieval/generation services, and PostgreSQL/`pgvector` persistence layer. See [ARCHITECTURE.md](./ARCHITECTURE.md) for detailed component diagrams, data model consolidation, and trade-offs.

---

## Project Status

- **Current Phase**: **Phase 0 — Initialization and Architecture** *(Complete — awaiting Phase 1 approval)*
- See [ROADMAP.md](./ROADMAP.md) for full phase deliverables and acceptance criteria.

---

## Repository Structure

```text
cipher/
├── AGENTS.md               # Persistent engineering & safety rules
├── ARCHITECTURE.md         # System architecture, schema & trade-offs
├── DESIGN.md               # Preliminary UI & functional design
├── ROADMAP.md              # Phased roadmap & acceptance criteria
├── README.md
├── .env.example            # Placeholder configuration (no secrets)
├── .gitignore
├── backend/                # FastAPI modular monolith (Phase 1+)
├── frontend/               # Next.js TypeScript UI (Phase 4+)
├── evaluation/             # Datasets, benchmarks, reports (Phase 3/5)
├── sample_documents/       # Synthetic/public demo PDFs only
├── scripts/                # Setup and utility scripts
├── docs/                   # Additional technical docs & diagrams
└── .github/workflows/      # Free-tier CI workflows (Phase 6)
```

---

## Local Setup Notes (Phase 0)

> Full application dependencies and Docker Compose definitions will be introduced starting in **Phase 1** and **Phase 2**.

1. **Python Version**: Use **Python 3.11** (recommended for conflict-free wheels across `paddleocr`, `easyocr`, `torch`, and `pymupdf`) or Docker Linux containers.
2. **OneDrive Notice**: If your repository resides inside a OneDrive-synced folder on Windows, store heavy runtime artifacts (`.venv`, `node_modules`, Hugging Face model caches, and Docker Postgres volumes) outside OneDrive or inside Docker named volumes to prevent file-locking errors.
3. **Environment Configuration**: Copy `.env.example` to `.env` when Phase 1/2 begins and never commit `.env` or API keys.
