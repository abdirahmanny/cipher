import uuid
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.exceptions import StorageError
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import LocalStorageBackend, sanitize_filename
from app.services.ingestion.validator import validate_pdf_bytes
from tests.conftest import make_digital_pdf_bytes, make_encrypted_pdf_bytes


def test_sanitize_filename_blocks_traversal():
    assert sanitize_filename("../../etc/passwd") == "passwd.pdf"
    assert sanitize_filename("..\\..\\secret\\coa 1.pdf") == "coa_1.pdf"
    assert sanitize_filename("...").endswith(".pdf")


def test_storage_blocks_path_traversal(tmp_path: Path):
    storage = LocalStorageBackend(tmp_path / "vault")
    with pytest.raises(StorageError):
        storage.resolve_path("../../etc/passwd")


def test_validate_pdf_rejects_invalid_files():
    max_bytes = 5 * 1024 * 1024

    # Wrong extension
    res_ext = validate_pdf_bytes(b"%PDF-1.4...", filename="notes.txt", content_type="text/plain", max_bytes=max_bytes) if False else validate_pdf_bytes(b"%PDF-1.4...", filename="notes.txt", content_type="text/plain", max_size_bytes=max_bytes)
    assert not res_ext.valid
    assert "extension" in (res_ext.error or "").lower()

    # Empty file
    res_empty = validate_pdf_bytes(b"", filename="empty.pdf", content_type="application/pdf", max_size_bytes=max_bytes)
    assert not res_empty.valid
    assert "empty" in (res_empty.error or "").lower()

    # Oversized file
    res_big = validate_pdf_bytes(b"%PDF-1.4" + b"0" * 100, filename="big.pdf", content_type="application/pdf", max_size_bytes=50)
    assert not res_big.valid
    assert "exceeds" in (res_big.error or "").lower()

    # Missing PDF magic bytes
    res_magic = validate_pdf_bytes(b"NOT_A_PDF_FILE", filename="fake.pdf", content_type="application/pdf", max_size_bytes=max_bytes)
    assert not res_magic.valid
    assert "%pdf-" in (res_magic.error or "").lower()

    # Corrupted PDF body
    res_corrupt = validate_pdf_bytes(b"%PDF-1.4\ncorrupted-garbage-bytes", filename="bad.pdf", content_type="application/pdf", max_size_bytes=max_bytes)
    assert not res_corrupt.valid

    # Encrypted PDF
    enc_bytes = make_encrypted_pdf_bytes()
    res_enc = validate_pdf_bytes(enc_bytes, filename="locked.pdf", content_type="application/pdf", max_size_bytes=max_bytes)
    assert not res_enc.valid
    assert "encrypted" in (res_enc.error or "").lower()


def test_ingestion_deduplication_and_workspace_isolation(db_session, test_settings: Settings):
    storage = LocalStorageBackend(test_settings.storage_path)
    service = IngestionService(db_session, test_settings, storage)
    ws_repo = WorkspaceRepository(db_session)

    ws1 = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    ws2 = ws_repo.create(name="Workspace Two", slug="workspace-two").id
    db_session.commit()

    pdf_bytes = make_digital_pdf_bytes([["CERTIFICATE OF ANALYSIS", "Document ID: COA-001"]])

    # First upload to ws1 succeeds
    r1 = service.ingest_pdf(
        workspace_id=ws1,
        original_filename="../unsafe/coa.pdf",
        content_type="application/pdf",
        content=pdf_bytes,
    )
    assert r1.status == "queued"
    assert r1.document_id is not None
    assert r1.job_id is not None
    assert r1.sha256_hash is not None

    # Second identical upload to ws1 is flagged as duplicate
    r2 = service.ingest_pdf(
        workspace_id=ws1,
        original_filename="coa_copy.pdf",
        content_type="application/pdf",
        content=pdf_bytes,
    )
    assert r2.status == "duplicate"
    assert r2.duplicate_of_document_id == r1.document_id

    # Identical PDF uploaded to ws2 succeeds independently
    r3 = service.ingest_pdf(
        workspace_id=ws2,
        original_filename="coa.pdf",
        content_type="application/pdf",
        content=pdf_bytes,
    )
    assert r3.status == "queued"
    assert r3.document_id != r1.document_id
