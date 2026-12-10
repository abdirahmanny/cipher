import uuid
from datetime import date

from app.core.config import Settings
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.rag import MetadataFiltersInput
from app.services.embeddings.base import (
    EmbeddingBatchResult,
    EmbeddingProvider,
    EmbeddingQueryResult,
)
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import LocalStorageBackend
from app.services.pipeline.orchestrator import DocumentPipelineOrchestrator
from app.services.retrieval.query_analyzer import analyze_query
from app.services.retrieval.reranker import MockRerankerProvider
from app.services.retrieval.service import SemanticRetrievalService
from tests.conftest import make_digital_pdf_bytes


class DeterministicTestEmbeddingProvider(EmbeddingProvider):
    model_name = "test-deterministic-384"
    model_version = "1.0"
    dimension = 384
    max_tokens = 512

    def _vec(self, text: str) -> list[float]:
        # Hash-bucket projection normalized to unit L2 norm
        import math

        vec = [0.0] * self.dimension
        for tok in text.lower().split():
            idx = hash(tok) % self.dimension
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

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
            latency_ms=0.5,
        )


def test_query_analyzer_distinguishes_explicit_vs_inferred_and_comparative() -> None:
    single_q = analyze_query(
        "What is the assay result in COA-NVB-2026-014-R2?",
        MetadataFiltersInput(organization="NovaBiologics"),
        apply_inferred=True,
    )
    assert single_q.identifiers == ["COA-NVB-2026-014-R2"]
    assert single_q.explicit_filters == {"organization": "NovaBiologics"}
    assert single_q.inferred_filters == {"doc_identifier": "COA-NVB-2026-014-R2"}
    assert single_q.effective_filters.doc_identifier == "COA-NVB-2026-014-R2"
    assert single_q.effective_filters.organization == "NovaBiologics"

    comp_q = analyze_query(
        "Compare COA-NVB-2026-014 and COA-NVB-2026-014-R2 revisions",
        apply_inferred=True,
    )
    assert comp_q.is_comparative_query is True
    assert comp_q.inferred_filters == {}
    assert comp_q.effective_filters.doc_identifier is None


def test_keyword_exact_id_metadata_filters_and_workspace_isolation(
    db_session,
    test_settings: Settings,
) -> None:
    ws_a = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    ws_b = WorkspaceRepository(db_session).create(name="WS B", slug="ws-b-kw").id
    db_session.commit()

    storage = LocalStorageBackend(test_settings.storage_path)
    ingestion = IngestionService(db_session, test_settings, storage)
    emb = DeterministicTestEmbeddingProvider()
    orch = DocumentPipelineOrchestrator(db_session, test_settings, storage, embedding_provider=emb)

    doc_r1 = make_digital_pdf_bytes([
        [
            "CERTIFICATE OF ANALYSIS",
            "Document ID: COA-NVB-2026-014",
            "Organization: NovaBiologics Synthetic Labs",
            "Revision: 1.0",
            "Effective Date: 2026-03-01",
            "Expiration Date: 2028-03-01",
            "Approved By: Dr. Elena Vance",
            "Lot Number: LOT-8841 | Assay Purity: 99.7% PASS.",
            "Page 1 of 1",
        ]
    ])
    doc_r2 = make_digital_pdf_bytes([
        [
            "CERTIFICATE OF ANALYSIS",
            "Document ID: COA-NVB-2026-014-R2",
            "Organization: NovaBiologics Synthetic Labs",
            "Revision: 2.0",
            "Effective Date: 2026-06-01",
            "Expiration Date: 2028-06-01",
            "Approved By: Dr. Elena Vance",
            "Lot Number: LOT-9902 | Assay Purity: 98.4% PASS.",
            "Page 1 of 1",
        ]
    ])
    doc_exp = make_digital_pdf_bytes([
        [
            "VENDOR CERTIFICATE",
            "Document ID: VC-EXP-2020-044",
            "Organization: Legacy Excipient Partners",
            "Effective Date: 2020-01-15",
            "Expiration Date: 2023-06-30",
            "Approved By: Thomas Wright",
            "Certified under ISO 9001.",
            "Page 1 of 1",
        ]
    ])

    for name, content, ws in [
        ("r1.pdf", doc_r1, ws_a),
        ("r2.pdf", doc_r2, ws_a),
        ("exp.pdf", doc_exp, ws_a),
        ("secret_b.pdf", doc_r2, ws_b),
    ]:
        up = ingestion.ingest_pdf(
            workspace_id=ws, original_filename=name, content_type="application/pdf", content=content
        )
        assert up.job_id is not None
        orch.run_job(up.job_id)

    retr = SemanticRetrievalService(
        db_session,
        test_settings,
        embedding_provider=emb,
        reranker_provider=MockRerankerProvider(),
    )

    # 1. Keyword strategy matches exact ID COA-NVB-2026-014-R2 first
    kw_res = retr.search(
        workspace_id=ws_a,
        query="What is the lot number in COA-NVB-2026-014-R2?",
        strategy="keyword",
        top_k=5,
    )
    assert kw_res.results
    assert kw_res.results[0].doc_identifier == "COA-NVB-2026-014-R2"
    assert kw_res.results[0].keyword_score is not None
    assert any("exact_metadata_id" in ev or "exact_text_id" in ev for ev in kw_res.results[0].matching_evidence)

    # 2. Metadata filters: effective date range & revision & compliance_status
    eff_filtered = retr.search(
        workspace_id=ws_a,
        query="Assay Purity",
        strategy="metadata_filtered",
        effective_date_from=date(2026, 5, 1),
        revision_number="2.0",
        top_k=5,
    )
    assert len(eff_filtered.results) == 1
    assert eff_filtered.results[0].doc_identifier == "COA-NVB-2026-014-R2"

    comp_filtered = retr.search(
        workspace_id=ws_a,
        query="ISO 9001",
        strategy="metadata_filtered",
        compliance_status="open_findings",
        top_k=5,
    )
    assert len(comp_filtered.results) == 1
    assert comp_filtered.results[0].doc_identifier == "VC-EXP-2020-044"

    # 3. Strict workspace isolation across ALL 5 retrieval strategies
    ws_empty = WorkspaceRepository(db_session).create(name="Empty", slug="ws-empty-5strat").id
    db_session.commit()
    for strat in ("keyword", "vector", "metadata_filtered", "hybrid_rrf", "hybrid_rerank"):
        isolated = retr.search(
            workspace_id=ws_empty,
            query="COA-NVB-2026-014-R2 Assay Purity LOT-9902",
            strategy=strat,  # type: ignore[arg-type]
            min_similarity=0.0,
            top_k=5,
        )
        assert isolated.results == [], f"Strategy {strat} leaked chunks into empty workspace"
