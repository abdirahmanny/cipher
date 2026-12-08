# DESIGN.md — Preliminary Application & UI Design

> **Status**: Preliminary functional specification (Phase 0). Detailed visual design (color tokens, typography scale, spacing system, component styling) will be finalized separately prior to Phase 4 frontend implementation.

---

## 1. Design Philosophy

**Cipher** is an AI Document Intelligence & Compliance Workbench—not a generic single-box chatbot. The UI prioritizes:
- **Traceability**: Every extracted metadata field, compliance flag, and RAG claim links back to a concrete document segment and PDF page.
- **Human-in-the-Loop Control**: Compliance findings require explicit human review (`Approve`, `Reject`, `Correct`) and clearly distinguish deterministic rule flags from AI-assisted suggestions.
- **Quantitative Transparency**: Model accuracy, OCR trade-offs, and retrieval gains are first-class views in the AI Evaluation Lab.

---

## 2. Information Architecture & Navigation

Primary workspace-scoped navigation (left sidebar + top workspace/status bar):

1. **Overview** (`/`) — Operational summary across the active workspace.
2. **Document Library** (`/documents`) — Ingestion, bundled segment inspection, metadata, and PDF preview.
3. **Intelligence Workspace** (`/workspace`) — Evidence-grounded Q&A with split-pane PDF citation navigation.
4. **Compliance Center** (`/compliance`) — Rule configuration, flagged findings queue, and human review workflow.
5. **AI Evaluation Lab** (`/evaluation`) — OCR, Retrieval, Generation (Ragas), and Compliance benchmark analytics.
6. **Processing Monitor** (`/jobs`) — Background job pipeline tracking, error logs, and retries.

Global persistent header controls:
- Active Workspace selector
- Active LLM/OCR mode indicator (read-only status badge)
- User account menu & sign-out

---

## 3. Page-by-Page Functional Requirements

### 3.1 Overview Dashboard (`/`)
- **KPI Summary Cards**: Total original PDFs, total split segments, active processing jobs, open compliance findings, documents pending human review.
- **Charts (Recharts)**: Document type distribution; compliance findings by severity (`High`, `Medium`, `Low`).
- **Activity & Health Panels**: Recent ingestion/review audit events; latest evaluation run summary scores; quick upload CTA.

### 3.2 Document Library (`/documents` & `/documents/[id]`)
- **Multi-PDF Upload Dropzone**: Client-side file type/size pre-check, upload progress, duplicate-hash notification.
- **Filter & Search Bar**: Filter by `document_type`, `validation_status`, `compliance_status`, `processing_status`, vendor/manufacturer, or date range.
- **Document & Segment Table**: Shows original bundled PDFs expandable into detected child `document_segments`, page ranges, classification confidence, and status badges.
- **Document Detail Drawer / Page**:
  - Embedded `PDF.js` viewer (`ssr: false`) with page jump controls.
  - Structured metadata inspector showing extracted fields, `extraction_method` (`regex` vs. `llm_assisted`), `validation_status`, and `source_evidence` snippets.
  - Actions: Reprocess document, run comparative OCR (single doc), delete document (with confirmation).

### 3.3 Intelligence Workspace (`/workspace`)
- **Split-Pane Layout**:
  - **Left/Center Pane (Query & Synthesis)**:
    - Pre-retrieval metadata filters (`document_type`, `vendor`, `manufacturer`, date range, specific documents).
    - Conversation history list + new session button.
    - Structured response cards displaying:
      - Answer prose with inline numbered citations (`[1]`, `[2]`).
      - **Insufficient Evidence Banner** when context cannot support a complete answer.
      - **Verification Badges** per citation (`Verified Grounded`, `Exists / Unverified Support`, `Rejected`).
      - Collapsible retrieval trace (retrieved chunks, RRF rank, cross-encoder score, latency).
  - **Right Pane (Evidence Viewer)**:
    - Interactive `PDF.js` viewer synchronized with citation clicks. Clicking `[1]` loads the cited document and jumps directly to the cited page with the source snippet highlighted in a side callout.

### 3.4 Compliance Center (`/compliance`)
- **Findings Queue**: Filterable by severity, rule, review status (`OPEN`, `APPROVED`, `REJECTED`, `CORRECTED`), and document type.
- **Side-by-Side Evidence Inspector**:
  - Rule ID, deterministic explanation, non-authoritative disclaimer badge, source page snippet, and quick link to open in PDF viewer.
  - Human review actions: Approve finding, Reject (false positive) with reason, or Correct underlying metadata field and re-evaluate.
- **Configurable Rules Tab**:
  - Enable/disable deterministic rules and adjust thresholds (e.g., `demo_max_document_age_years = 3` or `4`, required fields per document category).

### 3.5 AI Evaluation Lab (`/evaluation`)
- **4 Evaluation Tabs**:
  1. **OCR Comparison**: Recharts comparison of Tesseract vs. PaddleOCR vs. EasyOCR across CER, WER, metadata accuracy, failure rate, and latency.
  2. **Retrieval Benchmarks**: Grouped bar charts comparing Keyword-Only, Vector-Only, Hybrid (RRF), and Hybrid + Cross-Encoder Reranking across Recall@K, Precision@K, MRR, nDCG, and latency.
  3. **Generation (Ragas + Deterministic)**: Faithfulness, Answer Relevance, Context Precision/Recall, Citation Correctness, Unsupported Claim Rate, and LLM judge caveats.
  4. **Compliance Accuracy**: Precision, Recall, F1, False Positives, False Negatives on labeled evaluation datasets.
- **Run History Table**: Timestamp, dataset version, model/provider configuration snapshot, and raw report export (JSON/Markdown).

### 3.6 Processing Monitor (`/jobs`)
- **Job Pipeline Table**: Job ID, document filename, current stage (`INGEST -> EXTRACT -> OCR -> SPLIT -> CLASSIFY -> COMPLIANCE -> INDEX`), status (`QUEUED`, `RUNNING`, `SUCCEEDED`, `FAILED`, `INTERRUPTED`), duration, and retry count.
- **Error Inspector**: Expandable stack/error details for failed jobs.
- **Controls**: Bounded retry button for failed/interrupted jobs; live polling or manual refresh (no heavy WebSocket infrastructure required initially).
