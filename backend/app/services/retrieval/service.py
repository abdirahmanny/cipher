import time
import uuid
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from llama_index.core.retrievers import BaseRetriever
from llama_index.core.schema import NodeWithScore, QueryBundle, TextNode
from sqlalchemy.orm import Session

from app.core.cache import get_cache_registry, stable_cache_key
from app.core.config import Settings
from app.core.exceptions import ValidationError
from app.core.logging import get_logger
from app.core.metrics import get_telemetry
from app.models.rag import DocumentChunk
from app.repositories.rag_repo import ChunkRepository
from app.schemas.rag import (
    MetadataFiltersInput,
    RetrievalStrategy,
    RetrievalTraceRead,
    RetrievedChunkRead,
)
from app.services.embeddings.base import EmbeddingProvider
from app.services.embeddings.factory import get_embedding_provider
from app.services.retrieval.query_analyzer import analyze_query
from app.services.retrieval.reranker import BGECrossEncoderReranker, RerankerProvider
from app.services.retrieval.rrf import (
    FusedCandidate,
    RankedCandidateInput,
    reciprocal_rank_fusion,
)

logger = get_logger(__name__)


@dataclass
class SemanticSearchResult:
    results: list[RetrievedChunkRead]
    retrieval_latency_ms: float
    embedding_model: str
    embedding_version: str
    strategy: str = "vector"
    reranker_model: str | None = None
    rerank_fallback_used: bool = False
    trace: RetrievalTraceRead | None = None
    warnings: list[str] = field(default_factory=list)


class SemanticRetrievalService:
    """Unified Phase 2/3 retrieval service supporting keyword, vector, metadata, RRF, and rerank."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        *,
        embedding_provider: EmbeddingProvider | None = None,
        reranker_provider: RerankerProvider | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.chunk_repo = ChunkRepository(db)
        self.embedding_provider = embedding_provider or get_embedding_provider(settings)
        self._reranker_provider = reranker_provider

    def _get_reranker(self) -> RerankerProvider:
        if self._reranker_provider is None:
            self._reranker_provider = BGECrossEncoderReranker(self.settings)
        return self._reranker_provider

    def _chunk_to_read(
        self,
        chunk: DocumentChunk,
        *,
        similarity_score: float = 0.0,
        cosine_distance: float | None = None,
        keyword_score: float | None = None,
        rrf_score: float | None = None,
        rerank_score: float | None = None,
        vector_rank: int | None = None,
        keyword_rank: int | None = None,
        rrf_rank: int | None = None,
        rerank_rank: int | None = None,
        retrieval_sources: list[str] | None = None,
        matching_evidence: list[str] | None = None,
    ) -> RetrievedChunkRead:
        snap = chunk.metadata_snapshot or {}
        title = snap.get("title") or snap.get("filename")
        return RetrievedChunkRead(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            segment_id=chunk.segment_id,
            document_title=title,
            doc_identifier=snap.get("doc_identifier"),
            doc_type=chunk.doc_type,
            start_page=chunk.start_page,
            end_page=chunk.end_page,
            page_numbers=chunk.page_numbers or list(range(chunk.start_page, chunk.end_page + 1)),
            text=chunk.chunk_text,
            similarity_score=round(similarity_score, 4),
            cosine_distance=round(cosine_distance, 4) if cosine_distance is not None else None,
            keyword_score=round(keyword_score, 6) if keyword_score is not None else None,
            rrf_score=round(rrf_score, 8) if rrf_score is not None else None,
            rerank_score=round(rerank_score, 6) if rerank_score is not None else None,
            vector_rank=vector_rank,
            keyword_rank=keyword_rank,
            rrf_rank=rrf_rank,
            rerank_rank=rerank_rank,
            retrieval_sources=list(retrieval_sources or []),
            matching_evidence=list(matching_evidence or []),
            metadata=snap,
            embedding_model=chunk.embedding_model,
            embedding_version=chunk.embedding_version,
        )

    def search(
        self,
        *,
        workspace_id: uuid.UUID,
        query: str,
        strategy: RetrievalStrategy | None = None,
        top_k: int | None = None,
        min_similarity: float | None = None,
        keyword_candidates: int | None = None,
        vector_candidates: int | None = None,
        rrf_k: int | None = None,
        rerank_candidates: int | None = None,
        apply_inferred_filters: bool = False,
        filters: MetadataFiltersInput | None = None,
        document_ids: list[uuid.UUID] | None = None,
        doc_type: str | None = None,
        doc_identifier: str | None = None,
        organization: str | None = None,
        vendor_name: str | None = None,
        manufacturer: str | None = None,
        revision_number: str | None = None,
        effective_date_from: date | None = None,
        effective_date_to: date | None = None,
        expiration_date_from: date | None = None,
        expiration_date_to: date | None = None,
        compliance_status: str | None = None,
        use_cache: bool = True,
        use_hnsw: bool | None = None,
        hnsw_ef_search: int | None = None,
    ) -> SemanticSearchResult:
        cleaned_query = query.strip()
        if not cleaned_query:
            raise ValidationError("Search query cannot be empty.")
        if len(cleaned_query) > self.settings.RAG_MAX_QUERY_CHARS:
            raise ValidationError(
                f"Query length ({len(cleaned_query)}) exceeds maximum allowed "
                f"({self.settings.RAG_MAX_QUERY_CHARS} characters)."
            )

        active_strategy: str = strategy or self.settings.RETRIEVAL_DEFAULT_STRATEGY
        effective_top_k = top_k or self.settings.RAG_TOP_K_DEFAULT
        effective_min_sim = (
            self.settings.RAG_MIN_SIMILARITY_DEFAULT
            if min_similarity is None
            else min_similarity
        )
        kw_k = keyword_candidates or self.settings.RETRIEVAL_KEYWORD_CANDIDATES
        vec_k = vector_candidates or self.settings.RETRIEVAL_VECTOR_CANDIDATES
        effective_rrf_k = rrf_k or self.settings.RETRIEVAL_RRF_K
        rerank_k = rerank_candidates or self.settings.RERANKER_CANDIDATE_COUNT

        explicit_filters = filters or MetadataFiltersInput(
            document_ids=document_ids,
            doc_type=doc_type,
            doc_identifier=doc_identifier,
            organization=organization,
            vendor_name=vendor_name,
            manufacturer=manufacturer,
            revision_number=revision_number,
            effective_date_from=effective_date_from,
            effective_date_to=effective_date_to,
            expiration_date_from=expiration_date_from,
            expiration_date_to=expiration_date_to,
            compliance_status=compliance_status,  # type: ignore[arg-type]
        )
        use_inferred = apply_inferred_filters or (active_strategy == "metadata_filtered")
        analysis = analyze_query(
            cleaned_query,
            explicit_filters,
            apply_inferred=use_inferred,
        )
        eff_filters = analysis.effective_filters
        cache = get_cache_registry()
        telemetry = get_telemetry()
        cache_active = bool(use_cache and self.settings.CACHE_ENABLED)
        eff_hnsw = self.settings.VECTOR_SEARCH_USE_HNSW if use_hnsw is None else use_hnsw
        eff_ef = hnsw_ef_search if hnsw_ef_search is not None else self.settings.VECTOR_HNSW_EF_SEARCH
        filter_dict = eff_filters.model_dump(exclude_none=True, mode="json")
        res_cache_key = cache.retrieval_key(
            workspace_id=workspace_id,
            strategy=active_strategy,
            query=cleaned_query,
            top_k=effective_top_k,
            min_similarity=effective_min_sim,
            filters=filter_dict,
            extra={"kw": kw_k, "vec": vec_k, "rrf_k": effective_rrf_k, "rr": rerank_k, "hnsw": eff_hnsw},
        )
        if cache_active:
            t_lookup = time.perf_counter()
            hit, cached_res = cache.retrieval_results.get(res_cache_key)
            if hit and isinstance(cached_res, SemanticSearchResult):
                hit_ms = round((time.perf_counter() - t_lookup) * 1000.0, 2)
                telemetry.record_stage("retrieval_cache_hit", hit_ms)
                return replace(cached_res, retrieval_latency_ms=hit_ms)

        t_total = time.perf_counter()
        stage_latencies: dict[str, float] = {}
        candidate_counts: dict[str, int] = {}
        warnings: list[str] = []
        errors: list[str] = []
        fallback_used = False
        reranker_model_used: str | None = None
        reranker_version_used: str | None = None

        emb_model_name = self.embedding_provider.model_name
        emb_model_version = self.embedding_provider.model_version

        need_vector = active_strategy in (
            "vector",
            "metadata_filtered",
            "hybrid_rrf",
            "hybrid_rerank",
            "adaptive",
        )
        need_keyword = active_strategy in (
            "keyword",
            "metadata_filtered",
            "hybrid_rrf",
            "hybrid_rerank",
            "adaptive",
        )

        vec_rows: list[tuple[DocumentChunk, float]] = []
        kw_rows: list[tuple[DocumentChunk, float, list[str]]] = []

        if need_vector:
            try:
                t_emb = time.perf_counter()
                emb_key = stable_cache_key(
                    emb_model_name, emb_model_version, cleaned_query
                )
                emb_hit, cached_vec = (
                    cache.query_embeddings.get(emb_key) if cache_active else (False, None)
                )
                if emb_hit and cached_vec is not None:
                    q_vec = cached_vec
                else:
                    query_emb = self.embedding_provider.embed_query(cleaned_query)
                    emb_model_name = query_emb.model_name
                    emb_model_version = query_emb.model_version
                    q_vec = query_emb.vector
                    if cache_active:
                        cache.query_embeddings.set(emb_key, q_vec)
                stage_latencies["embedding_ms"] = round((time.perf_counter() - t_emb) * 1000.0, 2)

                t_vec = time.perf_counter()
                vec_limit = effective_top_k if active_strategy == "vector" else max(vec_k, effective_top_k)
                vec_rows = self.chunk_repo.search_vector(
                    workspace_id,
                    q_vec,
                    top_k=vec_limit,
                    filters=eff_filters,
                    use_hnsw=eff_hnsw,
                    hnsw_ef_search=eff_ef,
                )
                stage_latencies["vector_ms"] = round((time.perf_counter() - t_vec) * 1000.0, 2)
            except Exception as exc:
                if active_strategy == "vector":
                    raise
                errors.append(f"vector_retrieval_error: {exc}")
                warnings.append("Vector retrieval failed; falling back to available channel.")
                fallback_used = True
                stage_latencies.setdefault("vector_ms", 0.0)
        candidate_counts["vector_candidates"] = len(vec_rows)

        if need_keyword:
            try:
                t_kw = time.perf_counter()
                kw_limit = effective_top_k if active_strategy == "keyword" else max(kw_k, effective_top_k)
                kw_rows = self.chunk_repo.search_keyword(
                    workspace_id,
                    cleaned_query,
                    top_k=kw_limit,
                    ts_config=self.settings.FTS_TEXT_SEARCH_CONFIG,
                    identifiers=analysis.identifiers,
                    filters=eff_filters,
                )
                stage_latencies["keyword_ms"] = round((time.perf_counter() - t_kw) * 1000.0, 2)
            except Exception as exc:
                if active_strategy == "keyword":
                    raise
                errors.append(f"keyword_retrieval_error: {exc}")
                warnings.append("Keyword retrieval failed; falling back to vector channel.")
                fallback_used = True
                stage_latencies.setdefault("keyword_ms", 0.0)
        candidate_counts["keyword_candidates"] = len(kw_rows)

        results: list[RetrievedChunkRead] = []
        ranking_comparison: list[dict[str, Any]] = []

        if active_strategy == "vector":
            for rank_idx, (chunk, cosine_dist) in enumerate(vec_rows, start=1):
                sim = max(-1.0, min(1.0, 1.0 - float(cosine_dist)))
                if sim < effective_min_sim:
                    continue
                read_item = self._chunk_to_read(
                    chunk,
                    similarity_score=sim,
                    cosine_distance=float(cosine_dist),
                    vector_rank=rank_idx,
                    retrieval_sources=["vector"],
                )
                results.append(read_item)
                if len(ranking_comparison) < 15:
                    ranking_comparison.append(
                        {
                            "chunk_id": str(chunk.id),
                            "doc_identifier": read_item.doc_identifier,
                            "start_page": chunk.start_page,
                            "vector_rank": rank_idx,
                            "keyword_rank": None,
                            "rrf_rank": None,
                            "rerank_rank": None,
                            "final_rank": len(results),
                            "similarity_score": read_item.similarity_score,
                        }
                    )

        elif active_strategy == "keyword":
            for rank_idx, (chunk, kw_score, ev) in enumerate(kw_rows, start=1):
                read_item = self._chunk_to_read(
                    chunk,
                    similarity_score=0.0,
                    keyword_score=kw_score,
                    keyword_rank=rank_idx,
                    retrieval_sources=["keyword"],
                    matching_evidence=ev,
                )
                results.append(read_item)
                if len(ranking_comparison) < 15:
                    ranking_comparison.append(
                        {
                            "chunk_id": str(chunk.id),
                            "doc_identifier": read_item.doc_identifier,
                            "start_page": chunk.start_page,
                            "vector_rank": None,
                            "keyword_rank": rank_idx,
                            "rrf_rank": None,
                            "rerank_rank": None,
                            "final_rank": len(results),
                            "keyword_score": round(kw_score, 6),
                        }
                    )

        else:
            # Hybrid strategies: metadata_filtered, hybrid_rrf, hybrid_rerank
            vec_inputs: list[RankedCandidateInput] = []
            for rank_idx, (chunk, cosine_dist) in enumerate(vec_rows, start=1):
                sim = max(-1.0, min(1.0, 1.0 - float(cosine_dist)))
                if sim < effective_min_sim:
                    continue
                vec_inputs.append(
                    RankedCandidateInput(
                        chunk_id=str(chunk.id),
                        rank=rank_idx,
                        score=sim,
                        payload=(chunk, float(cosine_dist)),
                    )
                )

            kw_inputs: list[RankedCandidateInput] = []
            for rank_idx, (chunk, kw_score, ev) in enumerate(kw_rows, start=1):
                kw_inputs.append(
                    RankedCandidateInput(
                        chunk_id=str(chunk.id),
                        rank=rank_idx,
                        score=float(kw_score),
                        payload=(chunk, None),
                        matching_evidence=ev,
                    )
                )

            t_fuse = time.perf_counter()
            fused: list[FusedCandidate] = reciprocal_rank_fusion(
                vector_candidates=vec_inputs,
                keyword_candidates=kw_inputs,
                k=effective_rrf_k,
            )
            stage_latencies["fusion_ms"] = round((time.perf_counter() - t_fuse) * 1000.0, 2)
            candidate_counts["fused_candidates"] = len(fused)

            rerank_scores_by_id: dict[str, tuple[float, int]] = {}
            ordered_fused = fused

            should_rerank = False
            if fused:
                if active_strategy == "hybrid_rerank":
                    should_rerank = True
                elif active_strategy == "adaptive":
                    q_lower = cleaned_query.lower()
                    complex_cue = any(
                        cue in q_lower
                        for cue in ("compare", "difference", "conflict", "supersede", "versus", "contradict")
                    )
                    multi_id = len(analysis.identifiers) >= 2
                    exact_id_top1 = False
                    if not complex_cue and len(analysis.identifiers) == 1 and fused[0].keyword_rank == 1:
                        target_norm = analysis.identifiers[0].replace("-", "").replace(" ", "").upper()
                        top_chunk = fused[0].payload[0]
                        top_id = str((top_chunk.metadata_snapshot or {}).get("doc_identifier") or "")
                        top_id_norm = top_id.replace("-", "").replace(" ", "").upper()
                        top_txt_norm = top_chunk.chunk_text.replace("-", "").replace(" ", "").upper()
                        exact_id_top1 = target_norm == top_id_norm or target_norm in top_txt_norm
                    rrf_margin = (
                        fused[0].rrf_score - fused[1].rrf_score
                        if len(fused) >= 2
                        else 1.0
                    )
                    narrow_margin = rrf_margin < self.settings.RERANKER_ADAPTIVE_MARGIN_THRESHOLD
                    should_rerank = bool(complex_cue or multi_id or (narrow_margin and not exact_id_top1))
                    candidate_counts["adaptive_rerank_triggered"] = 1 if should_rerank else 0

            if should_rerank and fused:
                rerank_slice = fused[: max(1, rerank_k)]
                candidate_counts["rerank_candidates"] = len(rerank_slice)
                passages = [fc.payload[0].chunk_text for fc in rerank_slice]
                try:
                    reranker = self._get_reranker()
                    rr_res = reranker.score_pairs(cleaned_query, passages)
                    reranker_model_used = rr_res.model_name
                    reranker_version_used = rr_res.model_version
                    stage_latencies["rerank_ms"] = rr_res.latency_ms
                    telemetry.record_stage("rerank", rr_res.latency_ms)
                    scored_pairs = sorted(
                        zip(rerank_slice, rr_res.scores, strict=True),
                        key=lambda pair: (-pair[1], pair[0].rrf_rank, pair[0].chunk_id),
                    )
                    ordered_fused = [fc for fc, _ in scored_pairs]
                    for rr_rank, (fc, rr_score) in enumerate(scored_pairs, start=1):
                        rerank_scores_by_id[fc.chunk_id] = (rr_score, rr_rank)
                except Exception as exc:
                    fallback_used = True
                    errors.append(f"reranker_error: {exc}")
                    warnings.append(
                        f"Cross-encoder reranking unavailable ({exc}); fell back to hybrid_rrf order."
                    )
                    stage_latencies["rerank_ms"] = 0.0
                    logger.warning(
                        "Cross-encoder reranking failed; falling back to hybrid RRF",
                        extra={"extra_fields": {"error": str(exc)}},
                    )

            for _final_idx, fc in enumerate(ordered_fused[:effective_top_k], start=1):
                chunk_obj: DocumentChunk = fc.payload[0]
                cos_dist: float | None = fc.payload[1]
                rr_info = rerank_scores_by_id.get(fc.chunk_id)
                read_item = self._chunk_to_read(
                    chunk_obj,
                    similarity_score=fc.vector_score if fc.vector_score is not None else 0.0,
                    cosine_distance=cos_dist,
                    keyword_score=fc.keyword_score,
                    rrf_score=fc.rrf_score,
                    rerank_score=rr_info[0] if rr_info else None,
                    vector_rank=fc.vector_rank,
                    keyword_rank=fc.keyword_rank,
                    rrf_rank=fc.rrf_rank,
                    rerank_rank=rr_info[1] if rr_info else None,
                    retrieval_sources=fc.retrieval_sources,
                    matching_evidence=fc.matching_evidence,
                )
                results.append(read_item)

            for idx, fc in enumerate(ordered_fused[:15], start=1):
                chunk_obj = fc.payload[0]
                rr_info = rerank_scores_by_id.get(fc.chunk_id)
                snap = chunk_obj.metadata_snapshot or {}
                ranking_comparison.append(
                    {
                        "chunk_id": fc.chunk_id,
                        "doc_identifier": snap.get("doc_identifier"),
                        "start_page": chunk_obj.start_page,
                        "vector_rank": fc.vector_rank,
                        "keyword_rank": fc.keyword_rank,
                        "rrf_rank": fc.rrf_rank,
                        "rerank_rank": rr_info[1] if rr_info else None,
                        "final_rank": idx if idx <= effective_top_k else None,
                        "similarity_score": fc.vector_score,
                        "keyword_score": fc.keyword_score,
                        "rrf_score": fc.rrf_score,
                        "rerank_score": rr_info[0] if rr_info else None,
                    }
                )

        candidate_counts["returned_candidates"] = len(results)
        total_ms = round((time.perf_counter() - t_total) * 1000.0, 2)
        stage_latencies["total_retrieval_ms"] = total_ms
        telemetry.record_stage("retrieval", total_ms)

        trace = RetrievalTraceRead(
            workspace_id=workspace_id,
            strategy=active_strategy,
            applied_filters=eff_filters.model_dump(exclude_none=True, mode="json"),
            inferred_filters=analysis.inferred_filters,
            stage_latencies=stage_latencies,
            candidate_counts=candidate_counts,
            model_versions={
                "embedding_model": emb_model_name,
                "embedding_version": emb_model_version,
                "reranker_model": reranker_model_used,
                "reranker_version": reranker_version_used,
            },
            ranking_comparison=ranking_comparison,
            excluded_candidates=[],
            fallback_used=fallback_used,
            warnings=warnings,
            errors=errors,
        )

        search_out = SemanticSearchResult(
            results=results,
            retrieval_latency_ms=total_ms,
            embedding_model=emb_model_name,
            embedding_version=emb_model_version,
            strategy=active_strategy,
            reranker_model=reranker_model_used,
            rerank_fallback_used=fallback_used,
            trace=trace,
            warnings=warnings,
        )
        if cache_active:
            cache.retrieval_results.set(res_cache_key, search_out)
        return search_out


class CipherLlamaIndexRetriever(BaseRetriever):
    """LlamaIndex BaseRetriever adapter backed by canonical PostgreSQL document_chunks."""

    def __init__(
        self,
        retrieval_service: SemanticRetrievalService,
        *,
        workspace_id: uuid.UUID,
        strategy: RetrievalStrategy | None = None,
        top_k: int = 5,
        min_similarity: float | None = None,
        keyword_candidates: int | None = None,
        vector_candidates: int | None = None,
        rrf_k: int | None = None,
        rerank_candidates: int | None = None,
        apply_inferred_filters: bool = False,
        filters: MetadataFiltersInput | None = None,
        document_ids: list[uuid.UUID] | None = None,
        doc_type: str | None = None,
        doc_identifier: str | None = None,
        organization: str | None = None,
        vendor_name: str | None = None,
        manufacturer: str | None = None,
    ) -> None:
        super().__init__()
        self._service = retrieval_service
        self._workspace_id = workspace_id
        self._strategy = strategy
        self._top_k = top_k
        self._min_similarity = min_similarity
        self._keyword_candidates = keyword_candidates
        self._vector_candidates = vector_candidates
        self._rrf_k = rrf_k
        self._rerank_candidates = rerank_candidates
        self._apply_inferred_filters = apply_inferred_filters
        self._filters = filters
        self._document_ids = document_ids
        self._doc_type = doc_type
        self._doc_identifier = doc_identifier
        self._organization = organization
        self._vendor_name = vendor_name
        self._manufacturer = manufacturer
        self.last_search_result: SemanticSearchResult | None = None

    def _retrieve(self, query_bundle: QueryBundle) -> list[NodeWithScore]:
        search_res = self._service.search(
            workspace_id=self._workspace_id,
            query=query_bundle.query_str,
            strategy=self._strategy,
            top_k=self._top_k,
            min_similarity=self._min_similarity,
            keyword_candidates=self._keyword_candidates,
            vector_candidates=self._vector_candidates,
            rrf_k=self._rrf_k,
            rerank_candidates=self._rerank_candidates,
            apply_inferred_filters=self._apply_inferred_filters,
            filters=self._filters,
            document_ids=self._document_ids,
            doc_type=self._doc_type,
            doc_identifier=self._doc_identifier,
            organization=self._organization,
            vendor_name=self._vendor_name,
            manufacturer=self._manufacturer,
        )
        self.last_search_result = search_res

        nodes: list[NodeWithScore] = []
        for item in search_res.results:
            primary_score = (
                item.rerank_score
                if item.rerank_score is not None
                else (
                    item.rrf_score
                    if item.rrf_score is not None
                    else (item.keyword_score if item.keyword_score is not None else item.similarity_score)
                )
            )
            node = TextNode(
                id_=str(item.chunk_id),
                text=item.text,
                metadata={
                    "chunk_id": str(item.chunk_id),
                    "document_id": str(item.document_id),
                    "segment_id": str(item.segment_id),
                    "document_title": item.document_title,
                    "doc_identifier": item.doc_identifier,
                    "doc_type": item.doc_type,
                    "start_page": item.start_page,
                    "end_page": item.end_page,
                    "page_numbers": item.page_numbers,
                    "cosine_distance": item.cosine_distance,
                    "keyword_score": item.keyword_score,
                    "rrf_score": item.rrf_score,
                    "rerank_score": item.rerank_score,
                },
            )
            nodes.append(NodeWithScore(node=node, score=float(primary_score)))
        return nodes
