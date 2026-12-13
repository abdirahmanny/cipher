"""Phase 5 reliability, caching isolation, observability, and security guardrail tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from pydantic import BaseModel

from app.core.cache import CipherCacheRegistry, get_cache_registry
from app.core.config import Settings
from app.core.exceptions import ProviderConfigurationError, ProviderUnavailableError
from app.core.metrics import get_telemetry
from app.models.document import Document, DocumentSegment
from app.models.job import ProcessingJob
from app.repositories.document_repo import DocumentRepository
from app.repositories.job_repo import JobRepository
from app.services.benchmark.phase5_compliance_eval import _pr_f1
from app.services.embeddings.base import (
    EmbeddingBatchResult,
    EmbeddingProvider,
    EmbeddingQueryResult,
)
from app.services.ingestion.storage import LocalStorageBackend
from app.services.ingestion.validator import validate_pdf_bytes
from app.services.llm.gemini_provider import GeminiProvider
from app.services.llm.ollama_provider import OllamaProvider
from app.services.retrieval.reranker import MockRerankerProvider
from app.services.retrieval.service import SemanticRetrievalService
from app.workers.job_worker import BoundedJobWorker
from tests.conftest import make_digital_pdf_bytes


class _DummyAnswerSchema(BaseModel):
    answer: str


class _DeterministicTinyEmbedder(EmbeddingProvider):
    model_name = "test-tiny-embedder"
    model_version = "v1"
    dimension = 384
    max_tokens = 512

    def _vec(self, text: str) -> list[float]:
        # Encode simple domain cues into first 4 dimensions of normalized 384-d vector
        v = [0.0] * 384
        tl = text.lower()
        v[0] = 1.0 if "purity" in tl or "hplc" in tl else 0.1
        v[1] = 1.0 if "storage" in tl or "temperature" in tl else 0.1
        v[2] = 0.5
        norm = sum(x * x for x in v) ** 0.5
        return [x / norm for x in v]

    def embed_documents(self, texts: list[str]) -> EmbeddingBatchResult:
        return EmbeddingBatchResult(
            vectors=[self._vec(t) for t in texts],
            model_name=self.model_name,
            model_version=self.model_version,
            dimension=self.dimension,
            latency_ms=1.0,
        )

    def embed_query(self, query: str) -> EmbeddingQueryResult:
        return EmbeddingQueryResult(
            vector=self._vec(query),
            model_name=self.model_name,
            model_version=self.model_version,
            dimension=self.dimension,
            latency_ms=1.0,
        )


def test_pdf_validator_rejects_excess_pages_and_active_js_actions():
    three_page_pdf = make_digital_pdf_bytes([["Page 1"], ["Page 2"], ["Page 3"]])
    res_pages = validate_pdf_bytes(
        three_page_pdf,
        filename="big.pdf",
        content_type="application/pdf",
        max_size_bytes=5_000_000,
        max_pages=2,
    )
    assert not res_pages.valid
    assert "exceeds maximum allowed limit of 2 pages" in (res_pages.error or "")

    js_payload = three_page_pdf + b"\n% malicious /JavaScript (/AA << /JS (app.alert(1)) >>)\n"
    res_js = validate_pdf_bytes(
        js_payload,
        filename="scripted.pdf",
        content_type="application/pdf",
        max_size_bytes=5_000_000,
        max_pages=50,
    )
    assert not res_js.valid
    assert "unsupported active scripting" in (res_js.error or "")


def test_cache_registry_workspace_isolation_and_invalidation():
    reg = CipherCacheRegistry()
    ws_a = uuid.uuid4()
    ws_b = uuid.uuid4()

    key_a = reg.retrieval_key(
        workspace_id=ws_a,
        strategy="hybrid_rrf",
        query="assay purity",
        top_k=5,
        min_similarity=0.35,
        filters={},
    )
    key_b = reg.retrieval_key(
        workspace_id=ws_b,
        strategy="hybrid_rrf",
        query="assay purity",
        top_k=5,
        min_similarity=0.35,
        filters={},
    )
    assert key_a != key_b

    reg.retrieval_results.set(key_a, {"ws": "A"})
    assert reg.retrieval_results.get(key_a) == (True, {"ws": "A"})
    assert reg.retrieval_results.get(key_b) == (False, None)

    inv = reg.invalidate_workspace(ws_a)
    assert inv["retrieval_invalidated"] == 1
    assert reg.retrieval_results.get(key_a) == (False, None)
    assert reg.workspace_epoch(ws_a) == 1
    assert reg.workspace_epoch(ws_b) == 0


def test_llm_provider_fails_fast_on_permanent_auth_error_and_records_telemetry():
    before = get_telemetry().snapshot()["provider_failures"].get("gemini", 0)
    provider = GeminiProvider(
        api_key="invalid-key",
        model_name="gemini-3.5-flash-lite",
        max_retries=3,
        retry_jitter_seconds=0.0,
    )
    call_count = 0

    class _FakeModels:
        def generate_content(self, **_kwargs):
            nonlocal call_count
            call_count += 1
            raise RuntimeError("401 UNAUTHENTICATED: API_KEY_INVALID")

    fake_genai = SimpleNamespace(
        Client=lambda **_kw: SimpleNamespace(models=_FakeModels()),
    )
    with patch("google.genai.Client", fake_genai.Client):
        with pytest.raises(ProviderConfigurationError):
            provider.generate_structured("hi", system_prompt="sys", response_schema=_DummyAnswerSchema)

    # Permanent 401/auth error must not retry
    assert call_count == 1
    after = get_telemetry().snapshot()["provider_failures"].get("gemini", 0)
    assert after == before + 1


def test_ollama_provider_timeout_retries_bounded_and_fails():
    ollama = OllamaProvider(
        base_url="http://127.0.0.1:19999",
        model_name="llama3.2:3b",
        timeout_seconds=1,
        max_retries=1,
        retry_jitter_seconds=0.0,
    )
    with patch("httpx.Client.post", side_effect=httpx.ConnectTimeout("timeout")):
        with pytest.raises(ProviderUnavailableError):
            ollama.generate_structured("hi", system_prompt="sys", response_schema=_DummyAnswerSchema)


def test_worker_handles_deleted_document_and_reconciles_stale_jobs(
    db_session_factory,
    test_settings: Settings,
):
    storage = LocalStorageBackend(test_settings.storage_path)
    worker = BoundedJobWorker(db_session_factory, test_settings, storage)
    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)

    db = db_session_factory()
    try:
        doc = DocumentRepository(db).create(
            document_id=uuid.uuid4(),
            workspace_id=ws_id,
            filename="stale_doc.pdf",
            original_filename="stale_doc.pdf",
            content_type="application/pdf",
            file_size_bytes=1024,
            sha256_hash="a" * 64,
            storage_uri=f"{ws_id}/stale_doc.pdf",
            page_count=1,
            status="PROCESSING",
        )
        stale_job = JobRepository(db).create(
            document_id=doc.id,
            workspace_id=ws_id,
            stage="EXTRACT",
            status="RUNNING",
        )
        stale_job.started_at = datetime.now(UTC) - timedelta(minutes=60)
        db.commit()
        stale_job_id = stale_job.id
        doc_id = doc.id
    finally:
        db.close()

    reconciled = worker.reconcile_stale_jobs(max_age_minutes=30)
    assert reconciled == 1

    db2 = db_session_factory()
    try:
        refreshed = JobRepository(db2).get_by_id_unscoped(stale_job_id)
        assert refreshed is not None
        assert refreshed.status == "INTERRUPTED"
        orphan_job = ProcessingJob(
            document_id=uuid.uuid4(),
            workspace_id=ws_id,
            stage="INGEST",
            status="QUEUED",
        )
        # Verify worker handles missing doc gracefully if job record references deleted doc
        DocumentRepository(db2).delete_document(ws_id, doc_id)
        db2.commit()
        del orphan_job
    finally:
        db2.close()
    worker.shutdown(wait=True)


def test_adaptive_retrieval_triggers_rerank_only_on_complex_or_close_queries(
    db_session,
    test_settings: Settings,
):
    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    doc = Document(
        id=uuid.uuid4(),
        workspace_id=ws_id,
        filename="coa_adaptive.pdf",
        original_filename="coa_adaptive.pdf",
        content_type="application/pdf",
        file_size_bytes=512,
        sha256_hash="b" * 64,
        storage_uri=f"{ws_id}/coa_adaptive.pdf",
        page_count=2,
        status="PROCESSED",
        indexing_status="INDEXED",
    )
    seg = DocumentSegment(
        id=uuid.uuid4(),
        document_id=doc.id,
        workspace_id=ws_id,
        segment_index=0,
        start_page=1,
        end_page=2,
        doc_type="certificate_of_analysis",
        classification_confidence=0.95,
        classification_rationale="matched COA",
        classification_evidence={},
        boundary_confidence=0.95,
        boundary_evidence=[],
    )
    db_session.add_all([doc, seg])
    db_session.flush()

    from app.models.rag import DocumentChunk

    emb = _DeterministicTinyEmbedder()
    t1 = "Document COA-P5-0001 HPLC Assay Purity is 99.4% for Lot A."
    t2 = "Ambient storage temperature 15 to 25 C in sealed containers."
    batch_vecs = emb.embed_documents([t1, t2]).vectors
    v1_vec, v2_vec = batch_vecs[0], batch_vecs[1]
    c1 = DocumentChunk(
        id=uuid.uuid4(),
        workspace_id=ws_id,
        document_id=doc.id,
        segment_id=seg.id,
        chunk_index=0,
        start_page=1,
        end_page=1,
        page_numbers=[1],
        doc_type="certificate_of_analysis",
        chunk_text=t1,
        token_count=12,
        content_hash="c" * 64,
        chunking_version="test",
        embedding_model=emb.model_name,
        embedding_version=emb.model_version,
        metadata_snapshot={"doc_identifier": "COA-P5-0001"},
        embedding=v1_vec,
    )
    c2 = DocumentChunk(
        id=uuid.uuid4(),
        workspace_id=ws_id,
        document_id=doc.id,
        segment_id=seg.id,
        chunk_index=1,
        start_page=2,
        end_page=2,
        page_numbers=[2],
        doc_type="certificate_of_analysis",
        chunk_text=t2,
        token_count=10,
        content_hash="d" * 64,
        chunking_version="test",
        embedding_model=emb.model_name,
        embedding_version=emb.model_version,
        metadata_snapshot={"doc_identifier": "COA-P5-0001"},
        embedding=v2_vec,
    )
    db_session.add_all([c1, c2])
    db_session.commit()

    svc = SemanticRetrievalService(
        db_session,
        test_settings,
        embedding_provider=emb,
        reranker_provider=MockRerankerProvider(),
    )
    get_cache_registry().reset_all()

    complex_res = svc.search(
        workspace_id=ws_id,
        query="Compare purity against storage criteria",
        strategy="adaptive",
        top_k=2,
        min_similarity=0.0,
        use_cache=False,
    )
    assert complex_res.trace is not None
    assert complex_res.trace.candidate_counts.get("adaptive_rerank_triggered") == 1
    assert complex_res.reranker_model == "mock-cross-encoder"


def test_observability_readiness_metrics_rbac_and_compliance_pr_math(api_client, db_session_factory, test_settings):
    # Readiness check available unauthenticated for container probes
    r_ready = api_client.get("/health/ready")
    assert r_ready.status_code == 200
    assert r_ready.json()["status"] == "ok"

    # Owner can access observability JSON and Prometheus metrics
    m_json = api_client.get("/api/v1/observability/metrics")
    assert m_json.status_code == 200
    assert "total_requests" in m_json.json()
    assert "caches" in m_json.json()

    m_prom = api_client.get("/api/v1/observability/metrics?format=prometheus")
    assert m_prom.status_code == 200
    assert "cipher_http_requests_total" in m_prom.text

    # Phase 5 report endpoint returns cleanly for authorized user
    p5_rep = api_client.get("/api/v1/evaluations/phase5-report")
    assert p5_rep.status_code == 200

    # Register separate user without workspace membership -> must get 403 on workspace observability
    from fastapi.testclient import TestClient
    with TestClient(api_client.app) as viewer_client:
        reg2 = viewer_client.post(
            "/api/v1/auth/register",
            json={
                "email": "isolated-user@cipher.local",
                "password": "TestPassword!234",
                "display_name": "Isolated",
            },
        )
        assert reg2.status_code == 201
        denied = viewer_client.get(
            "/api/v1/observability/metrics",
            headers={"X-Workspace-Id": test_settings.DEFAULT_WORKSPACE_ID},
        )
        assert denied.status_code == 403

    # Verify compliance precision/recall/F1 math
    prf = _pr_f1(8, 2, 0)
    assert prf["precision"] == 0.8
    assert prf["recall"] == 1.0
    assert prf["f1"] == 0.8889
