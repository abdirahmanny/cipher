# Frontend (`cipher-frontend`)

Next.js App Router + TypeScript + Tailwind CSS enterprise workbench for Cipher Phases 4–5 (including the 5-tab AI Evaluation Dashboard and `adaptive` retrieval selector).

## Architecture & Routes

- **`src/types/api.ts`**: Strictly typed contracts synchronized with backend Pydantic v2 schemas.
- **`src/lib/api.ts`**: Centralized `fetch` client (`credentials: "include"` for `cipher_session` HttpOnly cookies, automatic `X-CSRF-Token` double-submit header on mutating methods, `X-Workspace-Id` active workspace header).
- **`src/lib/auth-context.tsx`**: Cookie-backed session bootstrap, workspace switching, and UI permission helper (`hasPermission(...)` mirroring server RBAC).
- **`src/components/`**: `AppShell` (collapsible sidebar, workspace switcher, workspace creator), `ProtectedRoute`, `PdfViewer` (`pdfjs-dist` client-only canvas using `/pdf.worker.min.mjs`), `CitationEvidencePanel`, `RetrievalTracePanel`, and UI primitives.
- **Routes**:
  - Public: `/login`, `/register`
  - Authenticated: `/` (Overview), `/documents`, `/documents/[id]`, `/intelligence`, `/compliance`, `/evaluation`, `/settings`

## Environment Variables

- `BACKEND_INTERNAL_URL`: Server-side rewrite target in `next.config.ts` (defaults to `http://backend:8000` in Docker or `http://127.0.0.1:8000` locally) so API requests stay same-origin under `/api/v1/*` and HttpOnly cookies/CSRF work cleanly.
- `NEXT_PUBLIC_API_BASE_URL`: Client display reference (optional; browser calls `/api/v1/*` same-origin rewrites).

## Development & Verification Commands

```bash
npm install --prefix frontend
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix frontend run e2e
```
