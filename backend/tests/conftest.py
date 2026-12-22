import io
import os
import sys
import uuid
from collections.abc import Generator
from pathlib import Path

import fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.database import Base, get_db
from app.main import create_app
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.ingestion.storage import LocalStorageBackend
from app.workers.job_worker import BoundedJobWorker


def pytest_configure() -> None:
    """Make top-level scripts/ importable when running pytest from backend/."""
    repo_root = Path(__file__).resolve().parents[2]
    if (repo_root / "scripts").is_dir() and str(repo_root) not in sys.path:
        sys.path.append(str(repo_root))


def make_digital_pdf_bytes(pages: list[list[str]]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    _, height = letter
    for lines in pages:
        y = height - 60
        for line in lines:
            c.setFont("Helvetica", 10.5)
            c.drawString(50, y, line)
            y -= 18
        c.showPage()
    c.save()
    return buf.getvalue()


def make_scanned_pdf_bytes(lines: list[str], *, rotate_deg: float = 0.0) -> bytes:
    img = Image.new("RGB", (1400, 1800), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    y = 80
    for line in lines:
        draw.text((80, y), line, fill=(10, 10, 10))
        y += 40
    if rotate_deg:
        img = img.rotate(rotate_deg, expand=False, fillcolor=(255, 255, 255))
    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")

    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_image(fitz.Rect(0, 0, 612, 792), stream=img_buf.getvalue())
    out = doc.tobytes()
    doc.close()
    return out


def make_mixed_pdf_bytes(digital_lines: list[str], scanned_lines: list[str]) -> bytes:
    d_bytes = make_digital_pdf_bytes([digital_lines])
    s_bytes = make_scanned_pdf_bytes(scanned_lines)
    merged = fitz.open()
    d_doc = fitz.open(stream=d_bytes, filetype="pdf")
    s_doc = fitz.open(stream=s_bytes, filetype="pdf")
    merged.insert_pdf(d_doc)
    merged.insert_pdf(s_doc)
    out = merged.tobytes()
    d_doc.close()
    s_doc.close()
    merged.close()
    return out


def make_encrypted_pdf_bytes() -> bytes:
    raw = make_digital_pdf_bytes([["CONFIDENTIAL TEST"]])
    doc = fitz.open(stream=raw, filetype="pdf")
    out = doc.tobytes(
        encryption=fitz.PDF_ENCRYPT_AES_256,
        owner_pw="owner-secret",
        user_pw="user-secret",
    )
    doc.close()
    return out


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    storage_dir = tmp_path / "storage"
    reports_dir = tmp_path / "reports"
    storage_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    root_or_app = Path(__file__).resolve().parents[1]
    eval_ds_dir = os.environ.get("EVALUATION_DATASETS_DIR") or str(
        root_or_app / "evaluation" / "datasets"
        if (root_or_app / "evaluation").exists()
        else root_or_app.parent / "evaluation" / "datasets"
    )
    sample_dir = os.environ.get("SAMPLE_DOCUMENTS_DIR") or str(
        root_or_app / "sample_documents"
        if (root_or_app / "sample_documents").exists()
        else root_or_app.parent / "sample_documents"
    )

    # Use TEST_DATABASE_URL if provided (e.g. Postgres in Docker), otherwise isolated SQLite file
    db_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test_cipher.db'}"
    return Settings(
        DATABASE_URL=db_url,
        LOCAL_STORAGE_DIR=str(storage_dir),
        EVALUATION_REPORTS_DIR=str(reports_dir),
        EVALUATION_DATASETS_DIR=eval_ds_dir,
        SAMPLE_DOCUMENTS_DIR=sample_dir,
        WORKER_MAX_CONCURRENCY=1,
        JOB_MAX_RETRIES=2,
        OCR_PRIMARY_ENGINE="tesseract",
        OCR_PAGE_TEXT_MIN_CHARS=50,
        LLM_PROVIDER="",
    )


@pytest.fixture
def db_session_factory(test_settings: Settings) -> Generator[sessionmaker[Session], None, None]:
    connect_args = {"check_same_thread": False} if test_settings.DATABASE_URL.startswith("sqlite") else {}
    engine = create_engine(test_settings.DATABASE_URL, connect_args=connect_args)
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    db = factory()
    try:
        WorkspaceRepository(db).ensure_default(
            uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID),
            test_settings.DEFAULT_WORKSPACE_NAME,
        )
    finally:
        db.close()

    try:
        yield factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def db_session(db_session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    db = db_session_factory()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def api_client(
    test_settings: Settings,
    db_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    from app.api.deps import get_app_settings, get_storage

    storage = LocalStorageBackend(test_settings.storage_path)
    worker = BoundedJobWorker(db_session_factory, test_settings, storage)

    app = create_app()

    def override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_app_settings] = lambda: test_settings
    app.dependency_overrides[get_storage] = lambda: storage

    # Bypass lifespan startup DB side effects on default engine by directly setting test worker
    app.state.worker = worker
    with TestClient(app, raise_server_exceptions=False) as client:
        app.state.worker = worker
        # Authenticate test client via real /auth/register + default workspace owner membership
        from app.models.auth import WorkspaceMembership

        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "test-owner@cipher.local",
                "password": "TestPassword!234",
                "display_name": "Test Owner",
            },
        )
        assert reg.status_code == 201, reg.text
        reg_data = reg.json()
        csrf_token = reg_data["csrf_token"]
        user_id = uuid.UUID(reg_data["user"]["id"])

        db = db_session_factory()
        try:
            default_ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
            # Attach default workspace as FIRST membership (earlier created_at) so omitted X-Workspace-Id resolves to default
            m = WorkspaceMembership(
                workspace_id=default_ws_id,
                user_id=user_id,
                role="owner",
                created_by_user_id=user_id,
            )
            db.add(m)
            db.commit()
        finally:
            db.close()

        client.headers[test_settings.CSRF_HEADER_NAME] = csrf_token
        yield client
    worker.shutdown(wait=True)
