"""Idempotent development & demo workspace seeding script for Cipher Phase 4.

Run inside backend container:
    docker compose exec backend python /app/scripts/seed_phase4_demo.py
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, "/app")

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.permissions import WorkspaceRole
from app.core.security import hash_password, normalize_email
from app.models.auth import User, WorkspaceMembership
from app.models.document import Document
from app.models.workspace import Workspace
from app.repositories.audit_repo import AuditRepository
from app.repositories.auth_repo import MembershipRepository, UserRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import LocalStorageBackend
from app.services.pipeline.orchestrator import DocumentPipelineOrchestrator

DEMO_PASSWORD = "CipherDevDemo!2026"

DEV_ACCOUNTS = (
    ("owner@cipher.local", "Minato", WorkspaceRole.OWNER.value),
    ("analyst@cipher.local", "Light Yagami", WorkspaceRole.ANALYST.value),
    ("viewer@cipher.local", "Thorfinn", WorkspaceRole.VIEWER.value),
)


def seed_demo() -> None:
    settings = get_settings()
    if not settings.DEMO_SEED_ENABLED:
        print("DEMO_SEED_ENABLED=false; refusing to seed development accounts.")
        return

    with get_session_factory()() as db:
        ws_repo = WorkspaceRepository(db)
        user_repo = UserRepository(db)
        mem_repo = MembershipRepository(db)
        audit_repo = AuditRepository(db)

        # Ensure isolated demo workspace exists
        demo_ws = ws_repo.get_by_slug("cipher-demo")
        if demo_ws is None:
            demo_ws = ws_repo.create(
                name="Cipher Demo Workspace",
                slug="cipher-demo",
                description="Isolated synthetic regulatory demo workspace (development only).",
            )
            db.commit()
            db.refresh(demo_ws)

        seeded_users: dict[str, User] = {}
        for email, display_name, _role in DEV_ACCOUNTS:
            norm = normalize_email(email)
            user = user_repo.get_by_email(norm)
            if user is None:
                user = user_repo.create(
                    email=norm,
                    display_name=display_name,
                    password_hash=hash_password(DEMO_PASSWORD),
                )
            elif user.display_name != display_name:
                user.display_name = display_name
            seeded_users[email] = user
        db.flush()

        # Assign Owner, Analyst, Viewer roles on cipher-demo
        owner_user = seeded_users["owner@cipher.local"]
        for email, _name, role in DEV_ACCOUNTS:
            u = seeded_users[email]
            if mem_repo.get_membership(demo_ws.id, u.id) is None:
                mem_repo.create(
                    workspace_id=demo_ws.id,
                    user_id=u.id,
                    role=role,
                    created_by_user_id=owner_user.id,
                )

        # Safely backfill ownership on any unowned existing workspaces (default, phase3-eval-ws)
        all_workspaces = list(db.scalars(select(Workspace)).all())
        for existing_ws in all_workspaces:
            if existing_ws.slug in ("eval-empty-isolation-ws",):
                continue
            member_count = int(
                db.scalar(
                    select(func.count()).where(WorkspaceMembership.workspace_id == existing_ws.id)
                )
                or 0
            )
            if member_count == 0:
                mem_repo.create(
                    workspace_id=existing_ws.id,
                    user_id=owner_user.id,
                    role=WorkspaceRole.OWNER.value,
                    created_by_user_id=owner_user.id,
                )

        audit_repo.record(
            action="workspace.demo_seeded",
            resource_type="workspace",
            resource_id=str(demo_ws.id),
            workspace_id=demo_ws.id,
            actor_user_id=owner_user.id,
            actor_email=owner_user.email,
            outcome="success",
            details={"accounts": [e for e, _, _ in DEV_ACCOUNTS]},
        )
        db.commit()

        # Ingest, process, and index curated synthetic sample PDFs into cipher-demo idempotently
        curated_files = [
            "01_digital_coa_novabiologics.pdf",
            "05_bundled_regulatory_packet.pdf",
            "07_conflicting_metadata_coa.pdf",
            "08_expired_vendor_certificate.pdf",
            "09_coa_novabiologics_rev2.pdf",
            "11_manufacturing_record_vanguard_rev3.pdf",
            "13_meridian_cold_chain_addendum.pdf",
            "15_adversarial_injection_notice.pdf",
        ]
        sample_dir = Path("/app/sample_documents")
        storage = LocalStorageBackend(settings.storage_path)
        ingestion = IngestionService(db, settings, storage)
        orchestrator = DocumentPipelineOrchestrator(db, settings, storage)

        existing_names = {
            d.original_filename
            for d in db.scalars(select(Document).where(Document.workspace_id == demo_ws.id)).all()
        }
        processed_count = 0
        for fname in curated_files:
            fpath = sample_dir / fname
            if not fpath.is_file() or fname in existing_names:
                continue
            up = ingestion.ingest_pdf(
                workspace_id=uuid.UUID(str(demo_ws.id)),
                original_filename=fname,
                content_type="application/pdf",
                content=fpath.read_bytes(),
            )
            if up.job_id is not None:
                orchestrator.run_job(up.job_id)
                processed_count += 1

        print(
            f"Demo seed complete for workspace '{demo_ws.slug}' ({demo_ws.id}). "
            f"Newly ingested documents: {processed_count}. Total demo accounts: {len(DEV_ACCOUNTS)}."
        )


if __name__ == "__main__":
    seed_demo()
