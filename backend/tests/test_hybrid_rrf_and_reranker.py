import pytest

from app.core.config import Settings
from app.services.embeddings.factory import get_embedding_provider
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import LocalStorageBackend
from app.services.pipeline.orchestrator import DocumentPipelineOrchestrator
from app.services.retrieval.reranker import BGECrossEncoderReranker, MockRerankerProvider
from app.services.retrieval.rrf import RankedCandidateInput, reciprocal_rank_fusion
from app.services.retrieval.service import SemanticRetrievalService
from tests.conftest import make_digital_pdf_bytes
from tests.test_keyword_and_metadata_retrieval import DeterministicTestEmbeddingProvider


def test_rrf_math_deduplication_missing_lists_and_tie_breaking() -> None:
    # Manually verify exact 1/(60+rank) values:
    # docA: vec rank 1 (1/61=0.01639344), kw rank 2 (1/62=0.01612903) -> sum = 0.03252247
    # docB: vec rank 2 (1/62=0.01612903), kw rank 1 (1/61=0.01639344) -> sum = 0.03252247 (TIE! break by best rank=1, then higher vector_score)
    # docC: vec rank 3 (1/63=0.01587302), absent in kw -> sum = 0.01587302
    # docD: absent in vec, kw rank 3 (1/63=0.01587302) -> sum = 0.01587302 (TIE with docC; docC has vector_score=0.7 > -1)
    fused = reciprocal_rank_fusion(
        vector_candidates=[
            RankedCandidateInput(chunk_id="chunk-a", rank=1, score=0.92, payload="A"),
            RankedCandidateInput(chunk_id="chunk-b", rank=2, score=0.81, payload="B"),
            RankedCandidateInput(chunk_id="chunk-c", rank=3, score=0.70, payload="C"),
        ],
        keyword_candidates=[
            RankedCandidateInput(chunk_id="chunk-b", rank=1, score=3.1, payload="B", matching_evidence=["term:x"]),
            RankedCandidateInput(chunk_id="chunk-a", rank=2, score=2.4, payload="A", matching_evidence=["term:y"]),
            RankedCandidateInput(chunk_id="chunk-d", rank=3, score=1.2, payload="D"),
        ],
        k=60,
    )
    assert len(fused) == 4  # Deduplicated by chunk_id
    assert [f.chunk_id for f in fused] == ["chunk-a", "chunk-b", "chunk-c", "chunk-d"]
    assert fused[0].rrf_rank == 1
    assert fused[0].rrf_score == pytest.approx((1 / 61) + (1 / 62), abs=1e-6)
    assert fused[0].vector_rank == 1
    assert fused[0].keyword_rank == 2
    assert set(fused[0].retrieval_sources) == {"vector", "keyword"}
    assert fused[2].keyword_rank is None
    assert fused[2].rrf_score == pytest.approx(1 / 63, abs=1e-6)
    assert fused[3].vector_rank is None


def test_reranker_fallback_to_hybrid_rrf_on_error(
    db_session,
    test_settings: Settings,
) -> None:
    import uuid

    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    storage = LocalStorageBackend(test_settings.storage_path)
    emb = DeterministicTestEmbeddingProvider()
    ingestion = IngestionService(db_session, test_settings, storage)
    orch = DocumentPipelineOrchestrator(db_session, test_settings, storage, embedding_provider=emb)

    up = ingestion.ingest_pdf(
        workspace_id=ws_id,
        original_filename="fallback_test.pdf",
        content_type="application/pdf",
        content=make_digital_pdf_bytes([
            [
                "CERTIFICATE OF ANALYSIS",
                "Document ID: COA-FB-001",
                "Organization: NovaBiologics",
                "Effective Date: 2026-01-01",
                "Approved By: Elena Vance",
                "Assay purity result is 99.5%.",
            ]
        ]),
    )
    assert up.job_id is not None
    orch.run_job(up.job_id)

    failing_reranker = MockRerankerProvider(raise_error=True)
    retr = SemanticRetrievalService(
        db_session,
        test_settings,
        embedding_provider=emb,
        reranker_provider=failing_reranker,
    )
    res = retr.search(
        workspace_id=ws_id,
        query="Assay purity COA-FB-001",
        strategy="hybrid_rerank",
        top_k=5,
        min_similarity=0.0,
    )
    assert len(res.results) >= 1
    assert res.rerank_fallback_used is True
    assert res.reranker_model is None
    assert res.results[0].rrf_score is not None
    assert res.results[0].rerank_score is None
    assert res.trace is not None and res.trace.fallback_used is True
    assert any("fell back" in w.lower() for w in res.warnings)


def test_real_bge_reranker_local_cpu_inference_and_hybrid_ordering(
    db_session,
    test_settings: Settings,
) -> None:
    """Real local CPU inference using BAAI/bge-small-en-v1.5 + BAAI/bge-reranker-base."""
    import uuid

    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    storage = LocalStorageBackend(test_settings.storage_path)
    emb = get_embedding_provider(test_settings)
    reranker = BGECrossEncoderReranker(test_settings)

    ingestion = IngestionService(db_session, test_settings, storage)
    orch = DocumentPipelineOrchestrator(db_session, test_settings, storage, embedding_provider=emb)

    docs = [
        (
            "distractor.pdf",
            make_digital_pdf_bytes([
                [
                    "VENDOR CERTIFICATE",
                    "Document ID: VC-DIST-01",
                    "Organization: Generic Excipient Co",
                    "Effective Date: 2026-01-01",
                    "Covers carton labeling audits and warehouse pallets.",
                ]
            ]),
        ),
        (
            "target.pdf",
            make_digital_pdf_bytes([
                [
                    "REGULATORY COMPLIANCE FORM",
                    "Document ID: SPEC-LEACH-77",
                    "Organization: Meridian BioPackaging Ltd",
                    "Effective Date: 2026-04-01",
                    "Analytical testing under USP <1663> measured Total Organic Carbon leachate < 0.50 mg/L.",
                ]
            ]),
        ),
    ]
    for fn, raw in docs:
        up = ingestion.ingest_pdf(
            workspace_id=ws_id, original_filename=fn, content_type="application/pdf", content=raw
        )
        assert up.job_id is not None
        orch.run_job(up.job_id)

    retr = SemanticRetrievalService(
        db_session, test_settings, embedding_provider=emb, reranker_provider=reranker
    )
    res = retr.search(
        workspace_id=ws_id,
        query="What Total Organic Carbon leachate level was measured under USP 1663?",
        strategy="hybrid_rerank",
        top_k=5,
        min_similarity=0.0,
    )
    assert res.rerank_fallback_used is False
    assert res.reranker_model == test_settings.HF_RERANKER_MODEL
    assert res.results[0].doc_identifier == "SPEC-LEACH-77"
    assert res.results[0].rerank_score is not None
    assert res.results[0].rerank_rank == 1
