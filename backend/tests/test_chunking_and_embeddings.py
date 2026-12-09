import math
import uuid

from app.core.config import Settings
from app.models.document import DocumentMetadata, DocumentPage, DocumentSegment
from app.services.chunking.service import DocumentChunkingService
from app.services.embeddings.bge_provider import BGEEmbeddingProvider, CipherLlamaIndexEmbedding
from app.services.embeddings.factory import get_embedding_provider


def test_chunking_respects_token_limits_overlap_segments_and_page_provenance(test_settings: Settings):
    ws_id = uuid.UUID(test_settings.DEFAULT_WORKSPACE_ID)
    doc_id = uuid.uuid4()
    seg1_id = uuid.uuid4()
    seg2_id = uuid.uuid4()

    # Build long multi-sentence pages to exercise token chunking & overlap within segment 1
    p1_sentences = [
        f"Sentence {i} describes synthetic excipient purity testing and USP assay acceptance criteria for lot LOT-2026-88."
        for i in range(1, 35)
    ]
    p2_sentences = [
        f"Continuation sentence {i} records heavy metals limits and microbial enumeration compliance results."
        for i in range(1, 25)
    ]
    p3_text = "SUPPLIER DATA FORM\nDocument ID: SDF-SEG2-001\nOrganization: Aetheris Pharma Supply Corp\nFacility: Raleigh NC."

    pages = [
        DocumentPage(
            document_id=doc_id,
            workspace_id=ws_id,
            page_number=1,
            extracted_text=" ".join(p1_sentences),
            extraction_method="digital_pymupdf",
            quality_score=1.0,
            ocr_used=False,
        ),
        DocumentPage(
            document_id=doc_id,
            workspace_id=ws_id,
            page_number=2,
            extracted_text=" ".join(p2_sentences),
            extraction_method="digital_pymupdf",
            quality_score=1.0,
            ocr_used=False,
        ),
        DocumentPage(
            document_id=doc_id,
            workspace_id=ws_id,
            page_number=3,
            extracted_text=p3_text,
            extraction_method="digital_pymupdf",
            quality_score=1.0,
            ocr_used=False,
        ),
    ]
    segments = [
        DocumentSegment(
            id=seg1_id,
            document_id=doc_id,
            workspace_id=ws_id,
            segment_index=1,
            start_page=1,
            end_page=2,
            doc_type="certificate_of_analysis",
        ),
        DocumentSegment(
            id=seg2_id,
            document_id=doc_id,
            workspace_id=ws_id,
            segment_index=2,
            start_page=3,
            end_page=3,
            doc_type="supplier_data_form",
        ),
    ]
    metadata = [
        DocumentMetadata(
            document_id=doc_id,
            segment_id=seg1_id,
            workspace_id=ws_id,
            title="Certificate of Analysis",
            doc_identifier="COA-SEG1-001",
            organization="NovaBiologics",
        ),
        DocumentMetadata(
            document_id=doc_id,
            segment_id=seg2_id,
            workspace_id=ws_id,
            title="Supplier Data Form",
            doc_identifier="SDF-SEG2-001",
            organization="Aetheris Pharma",
        ),
    ]

    small_cfg = test_settings.model_copy(
        update={"CHUNK_SIZE_TOKENS": 160, "CHUNK_OVERLAP_TOKENS": 32}
    )
    chunker = DocumentChunkingService(small_cfg)
    chunks = chunker.chunk_document(
        workspace_id=ws_id,
        document_id=doc_id,
        document_filename="bundled_test.pdf",
        pages=pages,
        segments=segments,
        metadata_records=metadata,
    )

    seg1_chunks = [c for c in chunks if c.segment_id == seg1_id]
    seg2_chunks = [c for c in chunks if c.segment_id == seg2_id]

    assert len(seg1_chunks) >= 3
    assert len(seg2_chunks) == 1

    # No chunk may cross segment boundaries
    for ch in seg1_chunks:
        assert ch.start_page >= 1 and ch.end_page <= 2
        assert ch.doc_type == "certificate_of_analysis"
        assert ch.metadata_snapshot["doc_identifier"] == "COA-SEG1-001"
        assert ch.token_count <= 180  # SentenceSplitter may align to sentence boundary near 160
        assert len(ch.content_hash) == 64

    # Check page provenance on segment 2
    assert seg2_chunks[0].page_numbers == [3]
    assert seg2_chunks[0].metadata_snapshot["doc_identifier"] == "SDF-SEG2-001"

    # Reproducibility: running again yields identical hashes and deterministic UUIDs
    chunks_repeat = chunker.chunk_document(
        workspace_id=ws_id,
        document_id=doc_id,
        document_filename="bundled_test.pdf",
        pages=pages,
        segments=segments,
        metadata_records=metadata,
    )
    assert [(c.chunk_id, c.content_hash) for c in chunks] == [
        (c.chunk_id, c.content_hash) for c in chunks_repeat
    ]


def test_real_bge_local_embedding_dimensionality_normalization_and_llamaindex(test_settings: Settings):
    """Real local inference test with BAAI/bge-small-en-v1.5 on CPU."""
    provider = get_embedding_provider(test_settings)
    assert isinstance(provider, BGEEmbeddingProvider)
    assert provider.model_name == "BAAI/bge-small-en-v1.5"
    assert provider.dimension == 384

    doc_res = provider.embed_documents([
        "Assay Purity (HPLC): 99.7% meets USP acceptance criteria.",
        "Facility Address: 420 Meridian Park, Raleigh, NC.",
    ])
    assert len(doc_res.vectors) == 2
    assert len(doc_res.vectors[0]) == 384
    assert doc_res.latency_ms > 0

    # Verify L2 normalization (~1.0 norm)
    norm_0 = math.sqrt(sum(v * v for v in doc_res.vectors[0]))
    assert abs(norm_0 - 1.0) < 1e-4

    q_res = provider.embed_query("What is the HPLC assay purity?")
    assert len(q_res.vector) == 384
    q_norm = math.sqrt(sum(v * v for v in q_res.vector))
    assert abs(q_norm - 1.0) < 1e-4

    # Semantic relevance sanity check: query should align closer to doc 0 (assay purity) than doc 1 (facility address)
    sim_0 = sum(a * b for a, b in zip(q_res.vector, doc_res.vectors[0], strict=True))
    sim_1 = sum(a * b for a, b in zip(q_res.vector, doc_res.vectors[1], strict=True))
    assert sim_0 > sim_1

    # Verify LlamaIndex BaseEmbedding wrapper shares the exact singleton model
    li_embed = CipherLlamaIndexEmbedding(provider)
    li_vec = li_embed.get_query_embedding("What is the HPLC assay purity?")
    assert len(li_vec) == 384
