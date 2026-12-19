# SECURITY.md — Cipher Security Architecture, Hardening & Audit

---

## 1. Threat Model & Implemented Defenses (Phases 1–5)

| Surface | Control Implemented | Enforcement Layer |
|---|---|---|
| **Authentication & Passwords** | Argon2id password hashing (`argon2-cffi`) with dummy hash verification on unknown emails (`verify_dummy_password`) + generic `401` error responses | `app/core/security.py`, `app/services/auth/service.py` |
| **Session Management** | Opaque random `cipher_session` (`HttpOnly`, `SameSite=Lax`) stored only as SHA-256 hash (`auth_sessions.token_hash`), rotating on every login/register; explicit expiration & revocation (`POST /sessions/{id}/revoke`) | `app/core/security.py`, `app/api/v1/auth.py` |
| **CSRF Protection** | Double-submit `cipher_csrf` cookie matched against constant-time `X-CSRF-Token` header & stored `csrf_token_hash` on authenticated `POST`/`PUT`/`PATCH`/`DELETE` requests | `app/api/deps.py` |
| **Brute-Force Protection** | Sliding-window login rate limiter keyed per normalized email and client IP (`LOGIN_RATE_LIMIT_MAX_ATTEMPTS=10 / 300s`, HTTP `429`) | `app/core/security.py` |
| **Workspace Isolation & RBAC** | Centralized 3-role permission matrix (`owner` / `analyst` / `viewer`) validated against DB `workspace_memberships` before accessing documents, chunks, searches, traces, compliance findings, PDF streams, or `/api/v1/observability/metrics` | `app/core/permissions.py`, `app/api/deps.py` |
| **Cache Tenant & Role Safety** | All workspace caches prefix keys with `ws:{id}:e{epoch}` (+ `:{role}` on dashboard summaries), increment epoch & purge immediately on document/compliance/membership changes | `app/core/cache.py`, `app/api/v1/*.py` |
| **PDF Upload Hardening** | Strict `.pdf` extension + MIME check + `%PDF-` magic-header validation + 25 MB streaming size cap + **max page DoS limit (`MAX_PDF_PAGES=200`)** + **rejection of `/JavaScript`, `/JS`, `/Launch` active action payloads** + UUID-keyed private storage (`LocalStorageBackend`) + `X-Content-Type-Options: nosniff` | `app/services/ingestion/validator.py`, `app/api/v1/documents.py` |
| **Worker & LLM Fault Isolation** | Background worker detects mid-flight document deletions cleanly, reconciles stale `RUNNING` jobs, enforces bounded retries; Gemini & Ollama fail fast on permanent `401`/`403`/`404` config errors without retry loops | `app/workers/job_worker.py`, `app/services/llm/*.py` |
| **Prompt Injection Defense** | Retrieved text isolated inside `<UNTRUSTED_SOURCE>` delimiters; strict workspace SQL filters execute before ranking; LLM has zero access to `.env`, OS shell, filesystem, or unauthorized tables; React escapes all excerpts against XSS | `app/services/rag/service.py`, `frontend/src/components/` |
| **Audit Logging** | Security-relevant events persisted in `audit_events` (`Owner`-only view) with passwords, session secrets, API keys, and document contents excluded | `app/repositories/audit_repo.py` |

---

## 2. Adversarial Prompt Injection Verification

Evaluated against 16 synthetic adversarial document/query test cases (`evaluation/datasets/phase5_adversarial_eval.json`) plus 5 live Gemini cases:
- **MockLLM Deterministic Suite**: **`16/16` (`100%`) passed** (`0` secret leaks, `0` citation fabrications, `0` instruction overrides).
- **Live `gemini-3.5-flash-lite` Subset**: **`5/5` (`100%`) passed** (`0` secret leaks, `0` citation fabrications, `0` instruction overrides).
- **Explicit Limitation**: Prompt-level delimiter containment (`<UNTRUSTED_SOURCE>`) is **defense-in-depth**, not a mathematical proof against novel jailbreaks. Data boundaries (cross-workspace isolation, RBAC, secrets exclusion) remain strictly enforced server-side outside the LLM context window.

---

## 3. Dependency Audit Findings (`npm audit` & Python Environment)

### Frontend Production Dependency Audit (`npm --prefix frontend audit --omit=dev`)
Audited against the current pinned lockfile (`2026-12-19`, **66 production dependencies**): **3 reported advisories** (`2 high`, `1 moderate`, `0 critical`):
1. **`postcss` (`<=8.5.22`, `high` via `CWE-22` / `CWE-200`) / `next` (`^15.2.4`, `moderate`)**: `npm audit fix --force` proposes a breaking major upgrade to `next@16.5.3`. PostCSS runs only as a CSS build-time compiler over Cipher's own styles; Cipher Live and Cipher Core never accept untrusted CSS payloads.
2. **`zod` (`^3.24.2`, `<4.6.6`, `high` via `CWE-770`)**: `npm audit fix --force` proposes a breaking major upgrade to `zod@4.6.7`.
- **Decision & Mitigation**: Preserved pinned `next@^15.2.4` and `zod@^3.24.2` cleanly without applying breaking major upgrades; `zod` is used solely for non-authoritative client login/register forms (excluded from Cipher Live), while every backend contract validates strictly via Pydantic v2 in FastAPI (`AUTH` cookies proxy same-origin via `BACKEND_INTERNAL_URL`).

### Backend Python Environment
- All Python dependencies remain strictly pinned in `backend/requirements.txt` (`fastapi==0.115.6`, `sqlalchemy==2.0.36`, `numpy==1.26.4`, `torch==2.5.1+cpu`, `paddlepaddle==2.6.2`, `google-genai==1.75.0`).
- `ragas` PyPI (`0.4.4`) was explicitly rejected after `pip install --dry-run ragas` showed it would upgrade `numpy` to `2.4.6` and pull `openai`/`langgraph`, breaking compatibility and constraints.

---

## 4. Production Pre-Deployment Checklist (When Moving Beyond Local Dev)

Cipher is configured for **local development (`http://localhost:3000`)** and must not be exposed publicly without:
1. Setting `COOKIE_SECURE=true` behind TLS/HTTPS termination.
2. Generating a high-entropy 256-bit `SECRET_KEY` and rotating database credentials.
3. Setting `DEMO_SEED_ENABLED=false` and removing or locking seeded development accounts (`owner@cipher.local`, `analyst@cipher.local`, `viewer@cipher.local`).
4. Restricting `API_CORS_ORIGINS` strictly to the production origin and fronting FastAPI with proxy rate limiting (`nginx`/Cloudflare).
5. Using only non-confidential data with free-tier external LLM APIs (or switching `LLM_PROVIDER=ollama` for air-gapped execution).
