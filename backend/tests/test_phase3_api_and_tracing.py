
from fastapi.testclient import TestClient

from app.api.deps import get_app_settings
from app.core.config import Settings
from tests.conftest import make_digital_pdf_bytes
from tests.test_rag_qa_and_api import _wait_for_job


def test_phase3_search_query_and_trace_endpoints_and_isolation(
    api_client: TestClient,
    test_settings: Settings,
) -> None:
    pdf_bytes = make_digital_pdf_bytes([
        [
            "SUPPLIER DATA FORM",
            "Document ID: SDF-TRACE-2026-07",
            "Organization: Aetheris Pharma Supply Corp",
            "Revision: 2.0",
            "Effective Date: 2026-03-15",
            "Approved By: Dr. Lukas Weber",
            "Facility Address: Werkstrasse 88, Basel, Switzerland.",
        ]
    ])
    up = api_client.post(
        "/api/v1/documents/upload",
        files=[("files", ("trace_test.pdf", pdf_bytes, "application/pdf"))],
    )
    assert up.status_code == 202
    job_id = up.json()["results"][0]["job_id"]
    assert _wait_for_job(api_client, job_id)["status"] == "SUCCEEDED"

    # 1. Hybrid RRF search returns trace & persisted trace_id
    s_resp = api_client.post(
        "/api/v1/rag/search",
        json={
            "query": "Werkstrasse 88 SDF-TRACE-2026-07",
            "strategy": "hybrid_rrf",
            "top_k": 3,
            "min_similarity": 0.0,
        },
    )
    assert s_resp.status_code == 200
    s_data = s_resp.json()
    assert s_data["strategy"] == "hybrid_rrf"
    assert s_data["total"] >= 1
    assert s_data["results"][0]["doc_identifier"] == "SDF-TRACE-2026-07"
    assert s_data["trace"] is not None
    trace_id = s_data["trace"]["trace_id"]
    assert trace_id is not None
    assert "fusion_ms" in s_data["trace"]["stage_latencies"]

    # 2. Trace retrieval endpoint + workspace isolation check
    tr_detail = api_client.get(f"/api/v1/rag/traces/{trace_id}")
    assert tr_detail.status_code == 200
    assert tr_detail.json()["strategy"] == "hybrid_rrf"

    ws_other = api_client.post(
        "/api/v1/workspaces", json={"name": "Trace Other WS", "slug": "trace-other-ws"}
    ).json()["id"]
    assert (
        api_client.get(
            f"/api/v1/rag/traces/{trace_id}", headers={"X-Workspace-Id": ws_other}
        ).status_code
        == 404
    )

    # 3. RAG query with mock LLM + hybrid verification + trace lookup by query_id
    mock_settings = test_settings.model_copy(update={"LLM_PROVIDER": "mock"})
    api_client.app.dependency_overrides[get_app_settings] = lambda: mock_settings
    qa_resp = api_client.post(
        "/api/v1/rag/query",
        json={
            "question": "Who approved SDF-TRACE-2026-07 and where is the facility?",
            "strategy": "hybrid_rrf",
            "semantic_verification_mode": "hybrid",
            "top_k": 3,
        },
    )
    assert qa_resp.status_code == 200
    qa_data = qa_resp.json()
    assert qa_data["strategy"] == "hybrid_rrf"
    assert qa_data["verification_summary"]["overall_status"] == "all_citations_supported"
    assert qa_data["citations"][0]["semantic_status"] == "supported"
    assert qa_data["trace"] is not None

    q_trace = api_client.get(f"/api/v1/rag/traces/{qa_data['query_id']}")
    assert q_trace.status_code == 200
    assert q_trace.json()["message_id"] == qa_data["query_id"]

    tr_list = api_client.get("/api/v1/rag/traces")
    assert tr_list.status_code == 200
    assert tr_list.json()["total"] >= 2
