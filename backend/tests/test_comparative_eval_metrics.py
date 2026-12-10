import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.services.benchmark.comparative_evaluation import (
    compute_hit_rate_at_k,
    compute_ndcg_at_k,
)
from tests.conftest import make_digital_pdf_bytes
from tests.test_rag_qa_and_api import _wait_for_job


def test_ndcg_and_hit_rate_math() -> None:
    expected = {"doc1.pdf", "doc2.pdf"}
    # Both retrieved at ranks 1 & 2, with duplicate doc1.pdf at rank 3 should still equal 1.0 (not > 1.0!)
    assert compute_ndcg_at_k(expected, ["doc1.pdf", "doc2.pdf", "doc1.pdf"], k=5) == 1.0
    assert compute_hit_rate_at_k(expected, ["x.pdf", "doc2.pdf"], k=5) == 1.0
    assert compute_hit_rate_at_k(expected, ["x.pdf", "y.pdf"], k=5) == 0.0
    # doc2.pdf only at rank 2 out of 2 ideal docs:
    # DCG = 1/log2(3) = 0.63093; IDCG = 1/log2(2) + 1/log2(3) = 1.63093 -> ~0.3869
    score = compute_ndcg_at_k(expected, ["x.pdf", "doc2.pdf"], k=5)
    assert 0.38 <= score <= 0.40


def test_comparative_evaluation_endpoint_separates_unanswerable_metrics(
    api_client: TestClient,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    # Upload one synthetic document
    pdf_bytes = make_digital_pdf_bytes([
        [
            "CERTIFICATE OF ANALYSIS",
            "Document ID: COA-EVAL-01",
            "Organization: NovaBiologics Synthetic Labs",
            "Effective Date: 2026-04-01",
            "Assay Purity: 99.6% PASS.",
        ]
    ])
    up = api_client.post(
        "/api/v1/documents/upload",
        files=[("files", ("eval_doc.pdf", pdf_bytes, "application/pdf"))],
    )
    assert up.status_code == 202
    assert _wait_for_job(api_client, up.json()["results"][0]["job_id"])["status"] == "SUCCEEDED"

    ds_file = tmp_path / "mini_comp_eval.json"
    ds_file.write_text(
        json.dumps(
            {
                "dataset_version": "mini-comp-v1",
                "items": [
                    {
                        "question_id": "q1_ans",
                        "category": "exact_identifier",
                        "question": "What is the Assay Purity in COA-EVAL-01?",
                        "expected_doc_filenames": ["eval_doc.pdf"],
                        "answerable": True,
                    },
                    {
                        "question_id": "q2_unans",
                        "category": "unanswerable",
                        "question": "What is the clinical trial enrollment count?",
                        "expected_doc_filenames": [],
                        "answerable": False,
                    },
                    {
                        "question_id": "q3_iso",
                        "category": "workspace_isolation",
                        "question": "Assay Purity COA-EVAL-01",
                        "expected_doc_filenames": [],
                        "target_empty_workspace": True,
                        "answerable": False,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    resp = api_client.post(
        "/api/v1/evaluations/comparative",
        json={
            "strategies": ["keyword", "vector", "hybrid_rrf"],
            "dataset_path": str(ds_file),
            "final_top_k": 5,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["suite"] == "retrieval_phase3_comparative"
    assert set(data["strategy_summaries"].keys()) == {"keyword", "vector", "hybrid_rrf"}
    rrf = data["strategy_summaries"]["hybrid_rrf"]
    # Answerable count is strictly 1 (not inflated by q2_unans or q3_iso!)
    assert rrf["answerable_questions"] == 1
    assert rrf["unanswerable_questions"] == 1
    assert rrf["recall_at_5"] == 1.0
    assert rrf["workspace_isolation_pass_rate"] == 1.0

    # List & get comparative runs
    list_resp = api_client.get("/api/v1/evaluations/comparative")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] >= 1
    get_resp = api_client.get(f"/api/v1/evaluations/comparative/{data['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == data["id"]
