# DESIGN.md — Cipher Design System

Frontend design tokens and routes shared across **Cipher Core** and **Cipher Live**.

---

## Theme & Assets

- **Logo (`frontend/src/components/brand/CipherLogo.tsx`)**: Three horizontal bars (`#F5F3FF` / glowing `#8B5CF6` middle bar) inside a dark rounded container (`favicon.svg`, `public/cipher-og.svg`, `public/demo-walkthrough-poster.svg`).
- **Backdrop (`AmbientMesh.tsx`, `globals.css`)**: Matte obsidian canvas (`#07070A`) with subtle pewter-slate silk lines and minimal constellation framing behind a stacked translucent glass document prism on the homepage.
- **Colors (`frontend/tailwind.config.ts`)**:
  - `canvas`: `#07070A` · `obsidian`: `#0A0A0F`
  - `surface`: `#101016` · `surface-elevated`: `#16161F` · `surface-hover`: `#1D1D29`
  - `border`: `#22222E` · `border-strong`: `#323244`
  - `accent`: `#7C3AED` · `accent-vibrant`: `#8B5CF6` · `accent-soft`: `#241447` · `accent-muted`: `#A78BFA`
  - `text-primary`: `#F4F4F8` · `text-secondary`: `#A1A1AA` · `text-muted`: `#71717A`
- **Typography & Motion**: `Inter` (`--font-sans`) + `JetBrains Mono` (`--font-mono`) with `tabular-nums`, quiet `150–250ms` transitions, and `prefers-reduced-motion` support.

---

## Routes

### Cipher Live (`NEXT_PUBLIC_APP_MODE=live`)
Backed by sanitized static JSON and synthetic PDFs via `DemoShell`:
- **Home (`/`, `/demo/home`)**: Split hero with centered navigation pill, `"Intelligence beyond the document."`, stacked document glyph, and `Explore Cipher` / `Watch Walkthrough` CTAs.
- **Overview (`/demo`)**: Showcase KPIs vs. benchmark corpus metrics, strategy bar chart, corpus summary, and quick-inspect links.
- **Documents (`/demo/documents`)**: Searchable synthetic PDF library, `PDF.js` page viewer, and tabbed text, metadata, chunk, and compliance views.
- **Intelligence (`/demo/intelligence`)**: Precomputed RAG Q&A explorer, claim verification evidence, inline PDF citations, and collapsible retrieval trace.
- **Compliance (`/demo/compliance`)**: Deterministic rule findings table with client-side triage preview.
- **Evaluation (`/demo/evaluation`)**: 5-tab benchmark explorer covering Retrieval, Generation, Document Intel, Compliance, and System Performance.
- **Architecture (`/demo/architecture`) & Walkthrough (`/demo/walkthrough`)**: System layout, free-hosting evaluation, and embedded video player.

### Cipher Core (Docker Stack)
Wrapped in `AppShell` + `ProtectedRoute` with sidebar workspace switcher, RBAC role badges, and sign-out:
- **Auth (`/login`, `/register`)**: Argon2id + HttpOnly session cookie + CSRF protection (redirected to `/` in `live` mode).
- **Overview (`/`)**: Workspace document/compliance KPIs, status charts, recent jobs, and recent queries.
- **Documents (`/documents`, `/documents/[id]`)**: Multi-PDF upload, job status tracking, and `PDF.js` viewer with provenance tabs.
- **Intelligence (`/intelligence`)**: Query history, retrieval strategy selector, metadata filters, claim checks, and pipeline inspector.
- **Compliance (`/compliance`)**: Rule findings review queue and Owner rule settings.
- **Evaluation (`/evaluation`) & Settings (`/settings`)**: Workspace evaluation runner/telemetry, member roles, invites, session revocation, and audit log.
