# Cipher Core — Video Walkthrough Recording Guide & Narration Script

Use this guide to record a clean, 2–3 minute technical walkthrough of **Cipher Core** running locally, then embed the finished recording into **Cipher Live**.

## 1. Environment Preparation & Privacy Checklist

Confirm your Docker services are up and seeded:

```powershell
docker compose up -d --build
docker compose ps
```

Ensure all three services (`cipher_postgres`, `cipher_backend`, `cipher_frontend`) show `healthy` / `running`, then open `http://localhost:3000`.

### Pre-Recording Privacy Checklist (Must Verify Before Recording)

- [ ] Close browser bookmarks bar, notifications, terminal windows containing `.env`, and password managers.
- [ ] Sign in ONLY using the personalized demo Owner account (`Minato`) — never show `.env`, `GEMINI_API_KEY`, or private filesystem paths on screen.
- [ ] Switch active workspace to **Cipher Demo Workspace** (`cipher-demo`).
- [ ] Keep `evaluation/public_demo/demo-pdfs/doc_055_safety_data_sheet_ocr_mixed.pdf` (`29 KB`) ready on desktop/file picker for a fast ~1–2 second live Tesseract OCR upload demo (do NOT upload bloated multi-MB scans during live capture).
- [ ] Record at **1920×1080**, 30 fps, crisp system dark UI zoom (`100%` Chrome scale), H.264 `.mp4`.

## 2. Verified Live Recording Sequence (~2m 45s)

| Timestamp | Screen / Action | Key Visual |
|---|---|---|
| **0:00 – 0:25** | Open `http://localhost:3000` signed in as **Minato** (`Owner`). Show Overview KPIs, severity breakdown, recent activity, and sidebar RBAC role pill. | Overview dashboard & clean slate technical palette |
| **0:25 – 0:55** | Navigate to **Documents**, drag-and-drop `doc_055_safety_data_sheet_ocr_mixed.pdf`, watch real ingestion job transition (`VALIDATED -> PROCESSED -> INDEXED`) in ~2 seconds. | Real SHA-256 ingestion & Tesseract OCR on Page 2 |
| **0:55 – 1:20** | Click `doc_055` (`SDS-P5-0055`), show split-pane **PDF.js viewer** on Page 2 alongside OCR text, metadata provenance, segments, and indexed chunks. | Page-level provenance + `ocr_used: true` badge |
| **1:20 – 1:45** | Open **Compliance**, filter `HIGH` severity findings (`VC-EXP-2020-044` expired certificate, `COA-CONF-2026-101` conflicting metadata). Click into audit trail in **Settings** briefly to show RBAC/audit logging. | Deterministic policy triage vs. human review audit |
| **1:45 – 2:25** | Open **Intelligence**, switch retrieval strategy to **Hybrid + Cross-Encoder Rerank**, run: `"What happened during the solvent purification temperature excursion in BMR-VNG-2026-518?"` Expand **Retrieval Inspector** showing stage latencies and rank changes, then click a verified citation link jumping straight back to the PDF page. | Hybrid retrieval trace + validated claim citations |
| **2:25 – 2:45** | Open **Evaluation Lab**, show the 5 tabs (`Retrieval`, `Generation`, `Document Intelligence`, `Compliance`, `System Performance`), highlight held-out `1.000` Recall@5 / `0.9964` MRR and open-source `$0` stack. | Reproducible 105-doc / 1,553-chunk benchmark evidence |

## 3. Timed Narration Script (~2m 45s at steady technical pace)

- **[0:00]** *"This is Cipher — a zero-cost modular monolith I built with FastAPI, Next.js, PostgreSQL, and pgvector for regulatory document intelligence, deterministic compliance checking, and evidence-grounded RAG."*
- **[0:18]** *"Authentication uses Argon2id, HttpOnly server-managed sessions, CSRF protection, and database-enforced Owner, Analyst, and Viewer RBAC."*
- **[0:25]** *"Let's upload a synthetic Safety Data Sheet whose second page is an embedded image scan. Cipher hashes the file with SHA-256 to prevent duplicates, checks page text quality, routes Page 1 directly to native PDF extraction, and automatically invokes Tesseract OCR on Page 2."*
- **[0:55]** *"Inside the document inspector, PDF.js renders the exact document alongside extracted page provenance, segment boundaries, indexed 480-token chunks, and normalized metadata fields."*
- **[1:20]** *"Deterministic compliance rules run independently of LLMs to flag expired vendor certificates or conflicting specification values, preserving supporting evidence for human triage and full audit logging."*
- **[1:45]** *"In the Intelligence workbench, queries run through PostgreSQL weighted GIN full-text search, pgvector cosine search, Reciprocal Rank Fusion, and a local CPU BGE cross-encoder reranker. Clicking any validated claim citation jumps straight to the exact PDF page."*
- **[2:20]** *"Every claim is backed by reproducible evaluations in the Evaluation Lab across 105 synthetic documents and 166 held-out questions — moving held-out Recall@5 from 57.5% vector-only to 100% with hybrid reranking while keeping total infrastructure cost at zero dollars."*

## 4. Export & Embed Into Cipher Live

1. Export 1080p H.264 `.mp4` (`CRF 20–22`, target `< 25 MB` or upload as an **Unlisted YouTube** video).
2. In your Vercel project settings for **Cipher Live** (`Settings → Environment Variables`), add:
   - `NEXT_PUBLIC_WALKTHROUGH_VIDEO_URL=<your unlisted YouTube URL or hosted .mp4 URL>`
3. Trigger a redeploy on Vercel; `/demo/walkthrough` will automatically switch from the preview poster card to an active embedded player.
