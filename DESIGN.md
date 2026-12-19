# DESIGN.md — Cipher Design System (Core & Live)

> **Status**: Updated through Phase 6 UI Redesign (Atmospheric Violet + Beveled Obsidian Design System & Option 5 Branding).

---

## 1. Visual Direction & Brand Identity

**Cipher** pairs a calm, luminous deep violet-indigo atmosphere with a crisp, beveled dark-obsidian software frame—designed to read as an authentic developer-grade document intelligence platform rather than a marketing landing page or single-box chatbot.

### 1.1 Logo & Brand Assets (`frontend/src/components/brand/CipherLogo.tsx`)
- **Mark**: Option 5 (**Redacted Bars**) — three horizontal rounded bars (`100 / 66 / 100` visual cadence with a subtle diagonal notch and glowing central violet bar) seated inside a `#0B0A16` rounded square container with a metallic rim gradient (`favicon.svg`, `public/cipher-og.svg`, and `public/demo-walkthrough-poster.svg`).
- **Atmospheric Overlay (`AmbientMesh.tsx`)**: Low-opacity `1px` silk Bézier wave ribbons and geometric constellation node lattices softly masked across the left backdrop and outer canvas without competing with foreground UI controls.

### 1.2 Color Tokens (`frontend/tailwind.config.ts` & `src/app/globals.css`)
- **Outer Atmospheric Canvas (`canvas`)**: `#0E0A22` with radial violet-indigo and subtle twilight-sapphire aurora glow layers (`.cipher-cosmos-bg`).
- **Beveled Workspace Surface (`obsidian`)**: `#0A0913` framed by `.cipher-obsidian-rim` (`1px` top-left lilac-to-sapphire catchlight gradient and deep ambient elevation) and `.cipher-workspace-glow`.
- **Card & Control Surfaces**:
  - Primary Surface (`surface`): `#100F1E` (`1px solid #262140` border + `.cipher-card-specular` inner top hairline `rgba(255,255,255,0.07)`)
  - Elevated Surface (`surface-elevated`): `#17152B`
  - Interactive Hover (`surface-hover`): `#1F1C38`
  - Strong Divider (`border-strong`): `#38305E`
- **Violet-Indigo & Accent Tokens**:
  - Primary Accent (`accent`): `#6D28D9` · Vibrant (`accent-vibrant`): `#7C3AED` · Soft Fill (`accent-soft`): `#2E1065`
  - Muted Highlight (`accent-muted`): `#C4B5FD` · Secondary Sky Telemetry (`accent-sky`): `#60A5FA`
- **Typography Contrast**: Primary `#F5F3FF`, Secondary `#B8B2D8`, Muted `#837CAE`.
- **Semantic Status Colors**:
  - Verified / Processed / Supported: Emerald (`#10B981` / `#34D399` badges)
  - Review Required / Partial / Warning: Amber (`#F59E0B`)
  - High Severity / Unsupported / Contradicted / Failed: Rose / Red (`#EF4444` / `#F43F5E`)

### 1.3 Typography & Motion Discipline
- **UI Sans (`--font-sans`)**: `Inter` (`cv02`, `cv03`, `cv04`, `cv11` stylistic features) with system sans fallbacks for clean scannable headers, labels, and compact controls.
- **Technical Monospace (`--font-mono`)**: `JetBrains Mono` with `tabular-nums` for document identifiers (`COA-NVB-2026-014`), revisions, candidate scores, latency timings, and audit logs.
- **Motion**: `12s` ambient pulse (`.cipher-ambient-breathe`) on the homepage centerpiece halo, restrained `150–250ms` UI transitions, and global `@media (prefers-reduced-motion: reduce)` suppression across CSS animations and interactive charts.

---

## 2. Information Architecture & Route Surfaces

### 2.1 Cipher Live Showcase (`NEXT_PUBLIC_APP_MODE=live`, Zero-Backend Mode)
Served cleanly from sanitized exported JSON fixtures and synthetic PDFs via `DemoShell`:
- **Homepage** (`/` and `/demo/home`): Centered Option 5 mark inside a subtle halo ring, headline (`"Intelligence beyond the document."`), concise subcopy, primary **Explore Cipher** CTA (`/demo/intelligence`), secondary **Watch Walkthrough** CTA (`/demo/walkthrough`), GitHub link, floating obsidian top navigation bar, and unobtrusive synthetic/precomputed disclosure.
- **Overview** (`/demo`): Curated showcase summary (`9` synthetic documents, `14` indexed chunks) juxtaposed clearly with full held-out benchmark corpus KPIs (`105` docs, `1,553` chunks), strategy bar chart, category/severity breakdown, and quick-inspect jump links.
- **Documents** (`/demo/documents`): Searchable synthetic PDF library, live `PDF.js` page canvas viewer (`zoom`/`page` controls), and tabbed provenance inspection (**Text**, **Metadata**, **Chunks**, **Rules**).
- **Intelligence** (`/demo/intelligence`): Precomputed real Gemini RAG Q&A explorer across curated prompts, inline page citations jumping directly into Documents (`?doc=...&page=N`), deterministic/claim-level verification checks, and interactive stage-progression **Retrieval Trace** replay.
- **Compliance** (`/demo/compliance`): Filterable deterministic policy rule queue with inline evidence drawer and client-only triage preview state.
- **Evaluation** (`/demo/evaluation`): Interactive 5-tab Phase 5 benchmark explorer covering held-out **Retrieval** accuracy vs. latency (`exact` cosine & `HNSW`), **Generation & Live Gemini**, **OCR & Document Intel**, **Compliance Rules**, and **System Performance & Load**.
- **Architecture** (`/demo/architecture`) & **Walkthrough** (`/demo/walkthrough`): Interactive Cipher Core vs. Cipher Live topology breakdown, zero-cost hosting feasibility comparison, and embedded walkthrough viewer.

### 2.2 Cipher Core Application (`cipher_frontend`, Local Docker Full-Stack)
Authenticated application wrapped in `AppShell` + `ProtectedRoute` with collapsible sidebar, workspace switcher, create-workspace modal, role indicator (`OWNER` / `ANALYST` / `VIEWER`), and session controls:
- **Public Auth Routes**: `/login` (Argon2id + HttpOnly `cipher_session` cookie + `cipher_csrf` double-submit token) and `/register`. *(In `NEXT_PUBLIC_APP_MODE=live`, Core private routes redirect safely back to `/`).*
- **Operational Overview** (`/`): Workspace-scoped KPIs, processing status & compliance severity charts, recent background jobs, and recent workspace queries.
- **Document Library & Inspector** (`/documents`, `/documents/[id]`): Drag-and-drop multi-PDF upload (`document:upload`), live pipeline job tracking, and authorization-checked `PDF.js` viewer synchronized with extracted pages, segments, chunks, metadata provenance, and compliance findings.
- **Intelligence Workspace** (`/intelligence`): Persistent PostgreSQL query history, pre-retrieval strategy switcher (`hybrid_rerank`, `adaptive`, `hybrid_rrf`, `keyword`, `vector`, `metadata_filtered`), metadata filters, claim-level verification panel, and `Owner`/`Analyst` pipeline inspector.
- **Compliance Center** (`/compliance`): Filterable deterministic findings workflow (`OPEN` / `APPROVED` / `REJECTED` / `CORRECTED`) and Owner-configurable policy rules.
- **AI Evaluation Lab** (`/evaluation`) & **Workspace Settings** (`/settings`): 5-tab persisted benchmark & observability telemetry dashboard, member role management (`last-owner` guard), single-use expiring invite links, active session revocation, and sanitized **Workspace Audit History**.
