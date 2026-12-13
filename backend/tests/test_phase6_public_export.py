"""Tests for the Phase 6 sanitized public demonstration export pipeline."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


def _load_exporter():
    candidates = [
        Path("/app/scripts/export_public_demo.py"),
        Path(__file__).resolve().parents[2] / "scripts" / "export_public_demo.py",
    ]
    for path in candidates:
        if path.is_file():
            spec = importlib.util.spec_from_file_location("export_public_demo", path)
            assert spec and spec.loader
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    pytest.skip("scripts/export_public_demo.py not mounted in current container")


def test_sanitize_public_payload_scrubs_private_fields() -> None:
    mod = _load_exporter()
    raw = {
        "document_id": "doc-1",
        "password_hash": "argon2id-secret",
        "token_hash": "session-secret",
        "storage_uri": "/app/local_storage/secret.pdf",
        "actor_email": "minato@cipher.local",
        "note": "Saved under /app/local_storage/abc.pdf safely",
    }
    cleaned = mod.sanitize_public_payload(raw)
    assert "password_hash" not in cleaned
    assert "token_hash" not in cleaned
    assert "storage_uri" not in cleaned
    assert "actor_email" not in cleaned
    assert "[private-storage]" in cleaned["note"]


def test_validate_public_bundle_rejects_secrets_and_missing_pdfs(tmp_path: Path) -> None:
    mod = _load_exporter()
    pdf_file = tmp_path / "sample.pdf"
    pdf_bytes = b"%PDF-1.4\nsynthetic"
    pdf_file.write_bytes(pdf_bytes)
    sha = hashlib.sha256(pdf_bytes).hexdigest()

    # Valid bundle passes
    mod.validate_public_bundle({"overview": {"title": "Synthetic CoA"}}, tmp_path, {"sample.pdf": sha})

    # Leaked demo user email fails
    with pytest.raises(ValueError, match="Sanitization check failed"):
        mod.validate_public_bundle(
            {"overview": {"owner": "owner@cipher.local"}},
            tmp_path,
            {"sample.pdf": sha},
        )

    # Leaked Gemini key prefix fails
    with pytest.raises(ValueError, match="Sanitization check failed"):
        mod.validate_public_bundle(
            {"overview": {"leak": "AIzaSyTestFakeKey1234567890ABCD"}},
            tmp_path,
            {"sample.pdf": sha},
        )

    # Checksum mismatch fails
    with pytest.raises(ValueError, match="Checksum mismatch"):
        mod.validate_public_bundle({"overview": {"ok": True}}, tmp_path, {"sample.pdf": "0" * 64})


def test_exported_public_demo_bundle_passes_sanitization_and_schema() -> None:
    mod = _load_exporter()
    root_candidates = [
        Path("/app/evaluation/public_demo"),
        Path(__file__).resolve().parents[2] / "evaluation" / "public_demo",
    ]
    pub_dir = next((p for p in root_candidates if (p / "manifest.json").is_file()), None)
    assert pub_dir is not None, "Exported public_demo bundle not found"

    manifest = json.loads((pub_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["sanitization_verified"] is True
    assert manifest["document_count"] == 9

    data_dir = pub_dir / "demo-data"
    pdf_dir = pub_dir / "demo-pdfs"
    payloads = {
        name: json.loads((data_dir / f"{name}.json").read_text(encoding="utf-8"))
        for name in ("overview", "documents", "intelligence", "compliance", "evaluation")
    }
    expected_pdfs = {item["filename"]: item["sha256"] for item in manifest["documents"]}
    mod.validate_public_bundle(payloads, pdf_dir, expected_pdfs)

    # Verify intelligence fixtures preserve valid exported structure and insufficient_evidence honesty
    intel_items = payloads["intelligence"]["items"]
    assert len(intel_items) == 7
    insufficient = next(i for i in intel_items if i["question_id"] == "demo_q_insufficient")
    assert insufficient["qa_response"]["answer_status"] == "insufficient_evidence"
