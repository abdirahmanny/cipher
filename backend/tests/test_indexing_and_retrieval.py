import uuid
from unittest.mock import MagicMock

from app.core.config import Settings
from app.repositories.document_repo import DocumentRepository
from app.repositories.job_repo import JobRepository
from app.repositories.rag_repo import ChunkRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.embeddings.factory import get_embedding_provider
from app.services.indexing.service import IndexingService
from app.services.ingestion.service import IngestionService
from app.services.ingestion.storage import LocalStorageBackend
from app.services.pipeline.orchestrator import DocumentPipelineOrchestrator
from app.services.retrieval.service import CipherLlamaIndexRetriever, SemanticRetrievalService
from app.workers.job_worker import BoundedJobWorker
from tests.conftest import make_digital_pdf_bytes


def _ingest_and_process(db_session, test_settings: Settings, ws_id: uuid.UUID, filename: str, pages: list[list[str]]):
    storage = LocalStorageBackend(test_settings.storage_path)
    ingestion = IngestionService(db_session, test_settings, storage)
    up = ingestion.ingest_pdf(
        workspace_id=ws_id,
        original_filename=filename,
        content_type="application/pdf",
        content=make_digital_pdf_bytes(pages),
    )
    assert up.status == "queued" and up.job_id and up.document_id
    orchestrator = DocumentPipelineOrchestrator(db_session, test_settings, storage)
    job = orchestrator.run_job(up.job_id)
    assert job.status == "SUCCEEDED"
    return up.document_id


def test_indexing_deduplication_reprocessing_and_failure_preservation(
    db_session,
    test_settings: Settings,
):
    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    doc_id = _ingest_and_process(
        db_session,
        test_settings,
        ws_id,
        "coa_index_test.pdf",
        [
            [
                "CERTIFICATE OF ANALYSIS",
                "Document ID: COA-IDX-001",
                "Organization: NovaBiologics Synthetic Labs",
                "Effective Date: 2026-03-01",
                "Expiration Date: 2028-03-01",
                "Approved By: Dr. Elena Vance",
                "Assay Purity (HPLC): 99.7% PASS",
                "Page 1 of 1",
            ]
        ],
    )

    doc_repo = DocumentRepository(db_session)
    chunk_repo = ChunkRepository(db_session)
    doc = doc_repo.get_by_id(ws_id, doc_id)
    assert doc is not None
    assert doc.indexing_status == "INDEXED"
    initial_count = chunk_repo.count_for_document(ws_id, doc_id)
    assert initial_count >= 1

    # Re-indexing unchanged content without force skips embedding generation
    indexer = IndexingService(db_session, test_settings)
    skip_res = indexer.index_document(ws_id, doc_id, force=False)
    assert skip_res.skipped_unchanged is True
    assert skip_res.chunk_count == initial_count

    # Force re-indexing replaces chunks cleanly without duplicates
    force_res = indexer.index_document(ws_id, doc_id, force=True)
    assert force_res.skipped_unchanged is False
    assert chunk_repo.count_for_document(ws_id, doc_id) == initial_count

    # Failed re-indexing must NOT destroy previously valid chunks
    failing_embedder = MagicMock()
    failing_embedder.model_name = "BAAI/bge-small-en-v1.5"
    failing_embedder.model_version = "bge-small-en-v1.5-norm-v1"
    failing_embedder.embed_documents.side_effect = RuntimeError("Simulated embedding OOM")

    broken_indexer = IndexingService(db_session, test_settings, embedding_provider=failing_embedder)
    try:
        broken_indexer.index_document(ws_id, doc_id, force=True)
        raise AssertionError("Expected RuntimeError")
    except RuntimeError:
        pass

    db_session.refresh(doc)
    assert doc.indexing_status == "INDEXED"
    assert doc.indexing_error is not None and "Simulated embedding OOM" in doc.indexing_error
    assert chunk_repo.count_for_document(ws_id, doc_id) == initial_count


def test_semantic_retrieval_ranking_filters_llamaindex_and_workspace_isolation(
    db_session,
    test_settings: Settings,
):
    ws1 = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    ws2 = WorkspaceRepository(db_session).create(name="Isolated WS2", slug="isolated-ws2").id
    db_session.commit()

    doc_coa = _ingest_and_process(
        db_session,
        test_settings,
        ws1,
        "coa_novabiologics.pdf",
        [
            [
                "CERTIFICATE OF ANALYSIS",
                "Document ID: COA-NVB-101",
                "Organization: NovaBiologics Synthetic Labs",
                "Manufacturer: NovaBiologics Site B",
                "Effective Date: 2026-03-01",
                "Approved By: Dr. Elena Vance",
                "Assay Purity (HPLC): 99.7% (Specification >= 99.0%) PASS.",
                "Page 1 of 1",
            ]
        ],
    )
    _doc_sdf = _ingest_and_process(
        db_session,
        test_settings,
        ws1,
        "sdf_aetheris.pdf",
        [
            [
                "SUPPLIER DATA FORM",
                "Document ID: SDF-AET-202",
                "Organization: Aetheris Pharma Supply Corp",
                "Vendor Name: Aetheris Pharma Supply Corp",
                "Effective Date: 2025-11-15",
                "Approved By: Marcus Sterling",
                "Facility Address: 420 Meridian Park, Raleigh, NC. Scope: Sterile Glass Vials.",
                "Page 1 of 1",
            ]
        ],
    )
    # Index a secret synthetic doc in Workspace 2
    _ingest_and_process(
        db_session,
        test_settings,
        ws2,
        "ws2_only.pdf",
        [
            [
                "VENDOR CERTIFICATE",
                "Document ID: VC-WS2-999",
                "Organization: Secret Workspace Two Corp",
                "Effective Date: 2026-01-01",
                "Approved By: Auditor Two",
                "Special Workspace Two Protocol: OMEGA-99.",
                "Page 1 of 1",
            ]
        ],
    )

    retriever = SemanticRetrievalService(
        db_session, test_settings, embedding_provider=get_embedding_provider(test_settings)
    )

    # 1. Ranking check
    res = retriever.search(
        workspace_id=ws1,
        query="What is the HPLC assay purity result?",
        top_k=2,
        min_similarity=0.0,
    )
    assert len(res.results) == 2
    assert res.results[0].document_id == doc_coa
    assert res.results[0].similarity_score >= res.results[1].similarity_score
    assert abs((1.0 - res.results[0].cosine_distance) - res.results[0].similarity_score) < 0.002

    # 2. Metadata & doc_type filtering
    filtered = retriever.search(
        workspace_id=ws1,
        query="facility address and supply scope",
        top_k=5,
        min_similarity=0.0,
        doc_type="supplier_data_form",
        organization="Aetheris",
    )
    assert len(filtered.results) == 1
    assert filtered.results[0].doc_identifier == "SDF-AET-202"

    # 3. Cross-workspace isolation: ws1 cannot retrieve ws2's OMEGA-99 document
    iso = retriever.search(
        workspace_id=ws1,
        query="Special Workspace Two Protocol OMEGA-99",
        top_k=5,
        min_similarity=0.0,
    )
    assert all(r.doc_identifier != "VC-WS2-999" for r in iso.results)

    # 4. LlamaIndex BaseRetriever wrapper over canonical PostgreSQL chunks
    li_retriever = CipherLlamaIndexRetriever(retriever, workspace_id=ws1, top_k=2, min_similarity=0.0)
    nodes = li_retriever.retrieve("HPLC assay purity")
    assert len(nodes) >= 1
    assert nodes[0].node.metadata["doc_identifier"] == "COA-NVB-101"


def test_interrupted_index_job_recovers_without_reextracting(
    db_session_factory,
    test_settings: Settings,
):
    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    storage = LocalStorageBackend(test_settings.storage_path)

    db = db_session_factory()
    try:
        doc_id = _ingest_and_process(
            db,
            test_settings,
            ws_id,
            "recover_idx.pdf",
            [["CERTIFICATE OF ANALYSIS", "Document ID: COA-REC-1", "Assay: 99.5%", "Page 1 of 1"]],
        )
        job_repo = JobRepository(db)
        orphaned = job_repo.create(
            document_id=doc_id,
            workspace_id=ws_id,
            max_retries=2,
            stage="INDEX",
            status="RUNNING",
        )
        db.commit()
        orphaned_id = orphaned.id
    finally:
        db.close()

    test_settings.AUTO_RECOVER_INTERRUPTED_JOBS = True
    worker = BoundedJobWorker(db_session_factory, test_settings, storage)
    try:
        summary = worker.recover_interrupted_jobs()
        assert summary["interrupted_found"] == 1
        assert summary["requeued_from_interrupted"] == 1
    finally:
        worker.shutdown(wait=True)

    db_check = db_session_factory()
    try:
        recovered = JobRepository(db_check).get_by_id(ws_id, orphaned_id)
        assert recovered is not None
        assert recovered.status == "SUCCEEDED"
        assert recovered.retry_count == 1
    finally:
        db_check.close()
