# DESIGN.md — Cipher Phase 4 Enterprise Design System

> **Status**: Implemented (Phase 4 — Full-Stack Document Intelligence Platform & RBAC).

---

## 1. Visual Direction & Design System

**Cipher** adopts a quiet, information-dense, technical enterprise aesthetic engineered for compliance analysts, engineers, and technical reviewers—never a generic marketing dashboard or single-box chatbot.

### 1.1 Color Tokens (`frontend/tailwind.config.ts` & `src/app/globals.css`)
- **Canvas**: `#0B0F14` (deep charcoal base)
- **Primary Surface / Panels**: `#11161D` (`1px solid #1E293B` subtle slate border)
- **Elevated Surface / Table Headers / Dropdowns**: `#18212C` (`#2E3A4E` strong divider)
- **Cool-Blue Primary Accent**: `#3B82F6` (hover `#60A5FA`, muted tint `#1D4ED8`)
- **Typography Contrast**: Primary `#E6EDF7`, Secondary `#94A3B8`, Muted `#64748B`
- **Semantic Status Colors**:
  - Verified / Processed / Supported: Emerald (`#10B981` / muted green badges)
  - Review Required / Partial / Warning: Amber (`#F59E0B`)
  - High Severity / Unsupported / Contradicted / Failed: Red (`#EF4444`)

### 1.2 Typography & Layout Hierarchy
- **UI Sans**: `Inter` (`--font-inter`) for clean scannable headers, labels, and tables.
- **Technical Monospace**: `JetBrains Mono` (`--font-mono`) with `tabular-nums` for document identifiers (`COA-NVB-2026-014`), revisions, SHA-256 digests, latency timings, candidate scores, and audit logs.
- **Motion Discipline**: Restrained transitions (`150ms` sidebar collapse, expandable drawers, modal focus) honoring `@media (prefers-reduced-motion: reduce)` with Recharts bar/scatter animations disabled for crisp instant quantitative inspection.

---

## 2. Information Architecture & Implemented Routes

### Public Auth Routes
- `/login`: Local email + password sign-in (`zod`-validated), rate-limited on the backend, HttpOnly cookie session + `cipher_csrf` token.
- `/register`: Self-service registration creating a user account and initial `Owner` workspace.

### Protected Application Shell (`AppShell` + `ProtectedRoute`)
Persistent collapsible sidebar, active workspace switcher, create-workspace modal, role badge (`OWNER` / `ANALYST` / `VIEWER`), breadcrumb bar, and single-click Sign Out. Navigation items respect server-granted permissions:

1. **Overview** (`/`) — Workspace-scoped operational KPIs (Total Documents, Processed & Indexed, Needs Attention, Open Findings), processing status & compliance severity Recharts bar charts, recent processing jobs, recent intelligence queries, and empty states.
2. **Document Library** (`/documents`) — Multi-PDF drag-and-drop upload (`document:upload` permission gated), real stage-based background job polling (`INGEST` -> `EXTRACT` -> `OCR` -> `SPLIT` -> `CLASSIFY` -> `COMPLIANCE` -> `INDEX`), search/status/type/compliance filters, sort controls, pagination, and Owner-only deletion confirmation modal.
3. **Document Detail & PDF Inspector** (`/documents/[id]`) — Authorization-protected `PDF.js` (`pdfjs-dist` v4, dynamic client render with `public/pdf.worker.min.mjs`) page viewer with zoom/jump controls synchronized with tabbed provenance panels: **Extracted Text** (method, OCR indicator, quality score, word count, warnings), **Metadata** (validation errors, missing indicators), **Segments & Chunks** (confidence + token count + page links), and **Findings**.
4. **Intelligence Workspace** (`/intelligence`) — Persistent workspace query history, pre-retrieval strategy switcher (`hybrid_rerank` Accuracy Default, `hybrid_rrf` Fast Interactive Default, `keyword`, `vector`, `metadata_filtered`), explicit metadata filter drawer, safe escaped answer rendering, **Citation & Evidence Panel** (structural validity, semantic claim status `supported`/`unsupported`/`contradicted`, deterministic number/date/identifier checks, expandable initial draft if bounded correction ran, citation page navigation `?page=N`), and expandable **Retrieval Pipeline Inspector** (`Query -> Retrieval -> Fusion -> Reranking -> Context -> Generation -> Verification`, candidate counts, stage latencies, ranking transitions, fallback alerts, restricted to `Owner`/`Analyst`).
5. **Compliance Center** (`/compliance`) — Filterable deterministic rule findings table (`OPEN` / `APPROVED` / `REJECTED` / `CORRECTED`), evidence snippets, citation links to PDF viewer page, modal review workflow (`compliance:review` permission), configurable rules tab (`compliance:manage_rules` Owner-only), and prominent disclaimer noting Cipher is a decision-support tool, not a regulatory authority.
6. **AI Evaluation Lab** (`/evaluation`) — Persisted Phase 3 5-strategy comparative benchmark visualizations (Recall@1, MRR, nDCG@5 bar chart; MRR vs. Latency scatter plot), ablation breakdown, bounded live Gemini subset results, OCR benchmark run log, explicit synthetic corpus badges (`15 docs · 17 chunks`), and Owner/Analyst-gated workspace benchmark execution (never auto-triggered on page load).
7. **Workspace Settings & Governance** (`/settings`) — Workspace metadata editor (`Owner`), RBAC member roster + role mutation + last-owner removal protection + single-use expiring local invitation token generator/acceptor, active session revocation panel, and Owner-only sanitized **Workspace Audit History**.
