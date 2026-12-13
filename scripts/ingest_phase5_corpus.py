"""Idempotent ingestion & indexing runner for the 105-document Phase 5 corpus."""

from __future__ import annotations

import json
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, "/app")

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.permissions import WorkspaceRole
from app.models.document import Document
from app.models.rag import DocumentChunk
from app.repositories.auth_repo import MembershipRepository, UserRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import LocalStorageBackend
from app.services.pipeline.orchestrator import DocumentPipelineOrchestrator

PHASE5_WS_SLUG = "phase5-eval-ws"
PHASE5_WS_NAME = "Phase 5 Expanded Benchmark Workspace"


def ingest_phase5_corpus(corpus_dir: Path | None = None) -> dict[str, object]:
    settings = get_settings()
    base_dir = corpus_dir or Path("/app/evaluation/phase5_corpus")
    pdfs = sorted(base_dir.glob("*.pdf"))
    if not pdfs:
        raise RuntimeError(f"No PDFs found in {base_dir}; run generate_phase5_corpus.py first.")

    t0 = time.perf_counter()
    with get_session_factory()() as db:
        ws_repo = WorkspaceRepository(db)
        ws = ws_repo.get_by_slug(PHASE5_WS_SLUG)
        if ws is None:
            ws = ws_repo.create(
                name=PHASE5_WS_NAME,
                slug=PHASE5_WS_SLUG,
                description="105-document synthetic Phase 5 benchmark workspace (retrieval, OCR, compliance, generation).",
            )
            db.commit()
            db.refresh(ws)

        # Grant owner membership to owner@cipher.local if present
        owner = UserRepository(db).get_by_email("owner@cipher.local")
        if owner is not None:
            mem_repo = MembershipRepository(db)
            if mem_repo.get_membership(ws.id, owner.id) is None:
                mem_repo.create(
                    workspace_id=ws.id,
                    user_id=owner.id,
                    role=WorkspaceRole.OWNER.value,
                    created_by_user_id=owner.id,
                )
                db.commit()

        # Ensure empty isolation control workspace exists
        iso_ws = ws_repo.get_by_slug("eval-empty-isolation-ws")
        if iso_ws is None:
            ws_repo.create(
                name="Eval Empty Isolation Workspace",
                slug="eval-empty-isolation-ws",
                description="Empty workspace used for negative isolation controls.",
            )
            db.commit()

        storage = LocalStorageBackend(settings.storage_path)
        ingestion = IngestionService(db, settings, storage)
        orchestrator = DocumentPipelineOrchestrator(db, settings, storage)

        existing = {
            d.original_filename: d
            for d in db.scalars(select(Document).where(Document.workspace_id == ws.id)).all()
        }

        newly_processed = 0
        failed = 0
        for idx, pdf_path in enumerate(pdfs, start=1):
            doc = existing.get(pdf_path.name)
            if doc is not None and doc.indexing_status == "INDEXED":
                continue
            up = ingestion.ingest_pdf(
                workspace_id=uuid.UUID(str(ws.id)),
                original_filename=pdf_path.name,
                content_type="application/pdf",
                content=pdf_path.read_bytes(),
            )
            if up.job_id is not None:
                job = orchestrator.run_job(up.job_id)
                newly_processed += 1
                if job.status != "SUCCEEDED":
                    failed += 1
            if idx % 20 == 0:
                print(f"Processed {idx}/{len(pdfs)} documents (newly={newly_processed})...")

        doc_count = int(
            db.scalar(select(func.count()).where(Document.workspace_id == ws.id)) or 0
        )
        indexed_doc_count = int(
            db.scalar(
                select(func.count()).where(
                    Document.workspace_id == ws.id, Document.indexing_status == "INDEXED"
                )
            )
            or 0
        )
        chunk_count = int(
            db.scalar(select(func.count()).where(DocumentChunk.workspace_id == ws.id)) or 0
        )

    elapsed_s = round(time.perf_counter() - t0, 2)
    out = {
        "workspace_id": str(ws.id),
        "workspace_slug": PHASE5_WS_SLUG,
        "total_documents": doc_count,
        "indexed_documents": indexed_doc_count,
        "total_chunks": chunk_count,
        "newly_processed": newly_processed,
        "failed_jobs": failed,
        "elapsed_seconds": elapsed_s,
    }
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    ingest_phase5_corpus()
