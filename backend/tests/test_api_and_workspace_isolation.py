import time
from pathlib import Path

from fastapi.testclient import TestClient

from scripts.generate_sample_documents import generate_all
from tests.conftest import make_digital_pdf_bytes


def _wait_for_job(client: TestClient, job_id: str, headers: dict[str, str] | None = None) -> dict:
    for _ in range(150):
        resp = client.get(f"/api/v1/jobs/{job_id}", headers=headers or {})
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in ("SUCCEEDED", "FAILED", "INTERRUPTED"):
            return data
        time.sleep(0.1)
    raise AssertionError(f"Job {job_id} did not finish in time")


def test_health_and_end_to_end_api_flow_and_workspace_isolation(api_client: TestClient):
    h_resp = api_client.get("/api/v1/health")
    assert h_resp.status_code == 200
    h_data = h_resp.json()
    assert h_data["status"] == "ok"
    assert h_data["components"]["database"]["status"] == "ok"
    assert h_data["components"]["storage"]["status"] == "ok"
    assert h_data["components"]["ocr"]["status"] == "ok"

    # Create two isolated workspaces
    ws_a = api_client.post(
        "/api/v1/workspaces",
        json={"name": "Alpha Lab", "slug": "alpha-lab"},
    )
    assert ws_a.status_code == 201
    ws_a_id = ws_a.json()["id"]

    ws_b = api_client.post(
        "/api/v1/workspaces",
        json={"name": "Beta Lab", "slug": "beta-lab"},
    )
    assert ws_b.status_code == 201
    ws_b_id = ws_b.json()["id"]

    pdf_bytes = make_digital_pdf_bytes([
        [
            "VENDOR CERTIFICATE",
            "Document ID: VC-API-2020-01",
            "Organization: Alpha Synthetic Corp",
            "Vendor Name: Alpha Synthetic Corp",
            "Effective Date: 2020-01-01",
            "Expiration Date: 2022-01-01",
            "Approved By: Jane Doe",
            "Hereby certifies ISO 9001 and cGMP compliance.",
            "Page 1 of 1",
        ]
    ])

    headers_a = {"X-Workspace-Id": ws_a_id}
    headers_b = {"X-Workspace-Id": ws_b_id}

    up_resp = api_client.post(
        "/api/v1/documents/upload",
        headers=headers_a,
        files=[("files", ("vendor_cert.pdf", pdf_bytes, "application/pdf"))],
    )
    assert up_resp.status_code == 202
    up_item = up_resp.json()["results"][0]
    assert up_item["status"] == "queued"
    doc_id = up_item["document_id"]
    job_id = up_item["job_id"]

    job_done = _wait_for_job(api_client, job_id, headers_a)
    assert job_done["status"] == "SUCCEEDED"

    # Inspect document details, pages, segments, metadata, and findings in Workspace A
    assert api_client.get(f"/api/v1/documents/{doc_id}", headers=headers_a).status_code == 200
    pages_resp = api_client.get(f"/api/v1/documents/{doc_id}/pages", headers=headers_a)
    assert pages_resp.status_code == 200
    assert pages_resp.json()["total"] == 1

    segs_resp = api_client.get(f"/api/v1/documents/{doc_id}/segments", headers=headers_a)
    assert segs_resp.status_code == 200
    assert segs_resp.json()[0]["doc_type"] == "vendor_certificate"

    meta_resp = api_client.get(f"/api/v1/documents/{doc_id}/metadata", headers=headers_a)
    assert meta_resp.status_code == 200
    assert meta_resp.json()[0]["doc_identifier"] == "VC-API-2020-01"

    findings_resp = api_client.get(f"/api/v1/documents/{doc_id}/findings", headers=headers_a)
    assert findings_resp.status_code == 200
    findings_data = findings_resp.json()
    assert findings_data["total"] >= 1
    assert "NOT legally authoritative" in findings_data["disclaimer"]
    finding_id = findings_data["items"][0]["id"]

    # Human review action on finding
    patch_resp = api_client.patch(
        f"/api/v1/compliance/findings/{finding_id}",
        headers=headers_a,
        json={"review_status": "APPROVED", "reviewer_notes": "Confirmed expired in QA review"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["review_status"] == "APPROVED"

    # Rule configuration endpoint
    rules_resp = api_client.get("/api/v1/compliance/rules", headers=headers_a)
    assert rules_resp.status_code == 200
    assert len(rules_resp.json()) >= 8
    upd_rule = api_client.patch(
        "/api/v1/compliance/rules/OVERDUE_REVIEW",
        headers=headers_a,
        json={"parameters": {"demo_max_document_age_years": 4}},
    )
    assert upd_rule.status_code == 200
    assert upd_rule.json()["parameters"]["demo_max_document_age_years"] == 4

    # Workspace isolation: Workspace B cannot read Workspace A's document, job, or finding
    assert api_client.get(f"/api/v1/documents/{doc_id}", headers=headers_b).status_code == 404
    assert api_client.get(f"/api/v1/jobs/{job_id}", headers=headers_b).status_code == 404
    assert (
        api_client.patch(
            f"/api/v1/compliance/findings/{finding_id}",
            headers=headers_b,
            json={"review_status": "REJECTED"},
        ).status_code
        == 404
    )
    assert api_client.get("/api/v1/documents", headers=headers_b).json()["total"] == 0


def test_ocr_benchmark_endpoint_real_tesseract(api_client: TestClient, tmp_path: Path):
    sample_dir = tmp_path / "samples"
    generate_all(sample_dir)
    manifest_path = str(sample_dir / "ocr_ground_truth" / "manifest.json")

    resp = api_client.post(
        "/api/v1/benchmarks/ocr",
        json={
            "engines": ["tesseract"],
            "preprocess": True,
            "dpi": 200,
            "dataset_manifest_path": manifest_path,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "COMPLETED"
    summary = data["summary_metrics"]["engines"]["tesseract"]
    assert summary["available"] is True
    assert summary["pages_evaluated"] == 3
    assert summary["mean_cer"] is not None
    assert summary["mean_wer"] is not None
    assert "unavailable" in summary["layout_recovery_metric"]

    # Retrieve persisted run
    run_id = data["id"]
    get_resp = api_client.get(f"/api/v1/benchmarks/ocr/{run_id}")
    assert get_resp.status_code == 200
    assert len(get_resp.json()["items"]) == 3
