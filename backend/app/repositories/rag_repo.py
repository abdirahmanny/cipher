import re
import uuid
from datetime import date
from typing import Any

from sqlalchemy import case, delete, exists, false, func, or_, select, text
from sqlalchemy.orm import Session, selectinload

from app.models.compliance import ComplianceFinding
from app.models.document import Document
from app.models.rag import Citation, Conversation, DocumentChunk, Message, RetrievalTrace
from app.schemas.rag import MetadataFiltersInput


def _normalize_id(val: str) -> str:
    return re.sub(r"[\s\-_./]+", "", val.upper())


def _safe_fts_tokens(query: str) -> list[str]:
    """Extract safe alphanumeric tokens for parameterized tsquery construction."""
    raw = re.findall(r"[A-Za-z0-9]+", query.lower())
    seen: set[str] = set()
    tokens: list[str] = []
    stopwords = {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "what",
        "when",
        "where",
        "which",
        "who",
        "will",
        "with",
    }
    for tok in raw:
        if len(tok) < 2 and not tok.isdigit():
            continue
        if tok in stopwords:
            continue
        if tok not in seen:
            seen.add(tok)
            tokens.append(tok)
    if not tokens:
        for tok in raw:
            if tok and tok not in seen:
                seen.add(tok)
                tokens.append(tok)
    return tokens[:24]


def _extract_matching_evidence(
    chunk: DocumentChunk, query: str, identifiers: list[str]
) -> list[str]:
    evidence: list[str] = []
    snap = chunk.metadata_snapshot or {}
    snap_id = str(snap.get("doc_identifier") or "")
    text_lower = (chunk.chunk_text or "").lower()
    norm_text = _normalize_id(chunk.chunk_text or "")
    norm_snap_id = _normalize_id(snap_id) if snap_id else ""

    for ident in identifiers:
        norm_ident = _normalize_id(ident)
        if not norm_ident:
            continue
        if norm_snap_id and norm_ident == norm_snap_id:
            evidence.append(f"exact_metadata_id:{snap_id}")
        elif ident.lower() in text_lower or norm_ident in norm_text:
            evidence.append(f"exact_text_id:{ident}")

    for tok in _safe_fts_tokens(query):
        if tok in text_lower or tok in (snap_id.lower()):
            if len(evidence) < 8:
                evidence.append(f"term:{tok}")
    return evidence


class ChunkRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_by_document(
        self,
        workspace_id: uuid.UUID,
        document_id: uuid.UUID,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[DocumentChunk], int]:
        base = select(DocumentChunk).where(
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.document_id == document_id,
        )
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        stmt = (
            base.order_by(DocumentChunk.start_page.asc(), DocumentChunk.chunk_index.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all()), int(total)

    def count_for_document(self, workspace_id: uuid.UUID, document_id: uuid.UUID) -> int:
        stmt = select(func.count()).where(
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.document_id == document_id,
        )
        return int(self.db.scalar(stmt) or 0)

    def get_latest_chunk_meta(
        self, workspace_id: uuid.UUID, document_id: uuid.UUID
    ) -> DocumentChunk | None:
        stmt = (
            select(DocumentChunk)
            .where(
                DocumentChunk.workspace_id == workspace_id,
                DocumentChunk.document_id == document_id,
            )
            .order_by(DocumentChunk.created_at.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def get_adjacent_chunks(
        self,
        workspace_id: uuid.UUID,
        segment_id: uuid.UUID,
        chunk_indices: list[int],
    ) -> list[DocumentChunk]:
        if not chunk_indices:
            return []
        stmt = (
            select(DocumentChunk)
            .where(
                DocumentChunk.workspace_id == workspace_id,
                DocumentChunk.segment_id == segment_id,
                DocumentChunk.chunk_index.in_(chunk_indices),
            )
            .order_by(DocumentChunk.chunk_index.asc())
        )
        return list(self.db.scalars(stmt).all())

    def replace_document_chunks(
        self,
        workspace_id: uuid.UUID,
        document_id: uuid.UUID,
        chunks: list[DocumentChunk],
    ) -> None:
        """Atomically replace all chunks for a document inside the caller's transaction."""
        self.db.execute(
            delete(DocumentChunk).where(
                DocumentChunk.workspace_id == workspace_id,
                DocumentChunk.document_id == document_id,
            )
        )
        for chunk in chunks:
            self.db.add(chunk)
        self.db.flush()

    def _resolve_filters(
        self,
        *,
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
    ) -> MetadataFiltersInput:
        if filters is not None:
            return filters
        return MetadataFiltersInput(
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

    def _apply_common_filters(
        self,
        stmt: Any,
        workspace_id: uuid.UUID,
        resolved: MetadataFiltersInput,
        *,
        is_postgres: bool,
    ) -> Any:
        if resolved.document_ids:
            stmt = stmt.where(DocumentChunk.document_id.in_(resolved.document_ids))
        if resolved.doc_type:
            stmt = stmt.where(func.lower(DocumentChunk.doc_type) == resolved.doc_type.lower())

        if resolved.compliance_status:
            finding_for_doc = ComplianceFinding.document_id == Document.id
            ws_finding = ComplianceFinding.workspace_id == workspace_id
            if resolved.compliance_status == "has_findings":
                stmt = stmt.where(exists().where(finding_for_doc, ws_finding))
            elif resolved.compliance_status == "open_findings":
                stmt = stmt.where(
                    exists().where(
                        finding_for_doc, ws_finding, ComplianceFinding.review_status == "OPEN"
                    )
                )
            elif resolved.compliance_status == "high_severity":
                stmt = stmt.where(
                    exists().where(
                        finding_for_doc,
                        ws_finding,
                        ComplianceFinding.severity.in_(["high", "critical"]),
                    )
                )
            elif resolved.compliance_status == "clean":
                stmt = stmt.where(~exists().where(finding_for_doc, ws_finding))

        if not is_postgres:
            return stmt

        if resolved.doc_identifier:
            stmt = stmt.where(
                DocumentChunk.metadata_snapshot["doc_identifier"].astext.ilike(
                    f"%{resolved.doc_identifier}%"
                )
            )
        if resolved.organization:
            stmt = stmt.where(
                DocumentChunk.metadata_snapshot["organization"].astext.ilike(
                    f"%{resolved.organization}%"
                )
            )
        if resolved.vendor_name:
            stmt = stmt.where(
                DocumentChunk.metadata_snapshot["vendor_name"].astext.ilike(
                    f"%{resolved.vendor_name}%"
                )
            )
        if resolved.manufacturer:
            stmt = stmt.where(
                DocumentChunk.metadata_snapshot["manufacturer"].astext.ilike(
                    f"%{resolved.manufacturer}%"
                )
            )
        if resolved.revision_number:
            stmt = stmt.where(
                DocumentChunk.metadata_snapshot["revision_number"].astext.ilike(
                    f"%{resolved.revision_number}%"
                )
            )
        if resolved.effective_date_from:
            iso = resolved.effective_date_from.isoformat()
            stmt = stmt.where(
                DocumentChunk.metadata_snapshot["effective_date"].astext.is_not(None),
                DocumentChunk.metadata_snapshot["effective_date"].astext >= iso,
            )
        if resolved.effective_date_to:
            iso = resolved.effective_date_to.isoformat()
            stmt = stmt.where(
                DocumentChunk.metadata_snapshot["effective_date"].astext.is_not(None),
                DocumentChunk.metadata_snapshot["effective_date"].astext <= iso,
            )
        if resolved.expiration_date_from:
            iso = resolved.expiration_date_from.isoformat()
            stmt = stmt.where(
                DocumentChunk.metadata_snapshot["expiration_date"].astext.is_not(None),
                DocumentChunk.metadata_snapshot["expiration_date"].astext >= iso,
            )
        if resolved.expiration_date_to:
            iso = resolved.expiration_date_to.isoformat()
            stmt = stmt.where(
                DocumentChunk.metadata_snapshot["expiration_date"].astext.is_not(None),
                DocumentChunk.metadata_snapshot["expiration_date"].astext <= iso,
            )
        return stmt

    def _matches_sqlite_snapshot(
        self, chunk: DocumentChunk, resolved: MetadataFiltersInput
    ) -> bool:
        snap = chunk.metadata_snapshot or {}
        if resolved.doc_identifier and resolved.doc_identifier.lower() not in str(
            snap.get("doc_identifier") or ""
        ).lower():
            return False
        if resolved.organization and resolved.organization.lower() not in str(
            snap.get("organization") or ""
        ).lower():
            return False
        if resolved.vendor_name and resolved.vendor_name.lower() not in str(
            snap.get("vendor_name") or ""
        ).lower():
            return False
        if resolved.manufacturer and resolved.manufacturer.lower() not in str(
            snap.get("manufacturer") or ""
        ).lower():
            return False
        if resolved.revision_number and resolved.revision_number.lower() not in str(
            snap.get("revision_number") or ""
        ).lower():
            return False
        eff = snap.get("effective_date")
        if resolved.effective_date_from and (
            not eff or str(eff) < resolved.effective_date_from.isoformat()
        ):
            return False
        if resolved.effective_date_to and (
            not eff or str(eff) > resolved.effective_date_to.isoformat()
        ):
            return False
        exp = snap.get("expiration_date")
        if resolved.expiration_date_from and (
            not exp or str(exp) < resolved.expiration_date_from.isoformat()
        ):
            return False
        if resolved.expiration_date_to and (
            not exp or str(exp) > resolved.expiration_date_to.isoformat()
        ):
            return False
        return True

    def search_vector(
        self,
        workspace_id: uuid.UUID,
        query_embedding: list[float],
        *,
        top_k: int = 5,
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
        use_hnsw: bool | None = None,
        hnsw_ef_search: int | None = None,
    ) -> list[tuple[DocumentChunk, float]]:
        """Execute workspace-scoped exact cosine similarity search via pgvector (or SQLite fallback)."""
        bind = self.db.get_bind()
        is_postgres = bind is not None and bind.dialect.name == "postgresql"
        resolved = self._resolve_filters(
            filters=filters,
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
            compliance_status=compliance_status,
        )

        stmt = (
            select(DocumentChunk)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.workspace_id == workspace_id,
                Document.workspace_id == workspace_id,
                Document.indexing_status == "INDEXED",
            )
        )
        stmt = self._apply_common_filters(stmt, workspace_id, resolved, is_postgres=is_postgres)

        if is_postgres:
            if use_hnsw is False:
                self.db.execute(text("SET LOCAL enable_indexscan = off"))
                self.db.execute(text("SET LOCAL enable_bitmapscan = off"))
            elif use_hnsw is True:
                self.db.execute(text("SET LOCAL enable_seqscan = off"))
                if hnsw_ef_search is not None:
                    safe_ef = max(10, min(1000, int(hnsw_ef_search)))
                    self.db.execute(text(f"SET LOCAL hnsw.ef_search = {safe_ef}"))
            distance_col = DocumentChunk.embedding.cosine_distance(query_embedding).label(
                "cosine_distance"
            )
            pg_stmt = (
                stmt.add_columns(distance_col)
                .order_by(distance_col.asc(), DocumentChunk.id.asc())
                .limit(top_k)
            )
            rows = self.db.execute(pg_stmt).all()
            return [(row[0], float(row[1])) for row in rows]

        candidates = list(self.db.scalars(stmt).all())
        filtered = [ch for ch in candidates if self._matches_sqlite_snapshot(ch, resolved)]

        import numpy as np

        q = np.asarray(query_embedding, dtype=np.float32)
        q_norm = float(np.linalg.norm(q)) or 1.0
        scored: list[tuple[DocumentChunk, float]] = []
        for ch in filtered:
            v = np.asarray(ch.embedding, dtype=np.float32)
            v_norm = float(np.linalg.norm(v)) or 1.0
            cos_sim = float(np.dot(q, v) / (q_norm * v_norm))
            scored.append((ch, max(0.0, 1.0 - cos_sim)))
        scored.sort(key=lambda pair: (pair[1], str(pair[0].id)))
        return scored[:top_k]

    def search_keyword(
        self,
        workspace_id: uuid.UUID,
        query: str,
        *,
        top_k: int = 20,
        ts_config: str = "english",
        identifiers: list[str] | None = None,
        filters: MetadataFiltersInput | None = None,
    ) -> list[tuple[DocumentChunk, float, list[str]]]:
        """Execute workspace-scoped PostgreSQL full-text + identifier keyword retrieval."""
        bind = self.db.get_bind()
        is_postgres = bind is not None and bind.dialect.name == "postgresql"
        resolved = filters or MetadataFiltersInput()
        tokens = _safe_fts_tokens(query)
        ident_list = list(dict.fromkeys(identifiers or []))

        if not tokens and not ident_list:
            return []

        stmt = (
            select(DocumentChunk)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.workspace_id == workspace_id,
                Document.workspace_id == workspace_id,
                Document.indexing_status == "INDEXED",
            )
        )
        stmt = self._apply_common_filters(stmt, workspace_id, resolved, is_postgres=is_postgres)

        if is_postgres:
            safe_ws_text = re.sub(r"[^A-Za-z0-9\s\.]", " ", query).strip()
            strict_q = (
                func.websearch_to_tsquery(ts_config, safe_ws_text) if safe_ws_text else None
            )
            or_query_str = " | ".join(tokens) if tokens else ""
            or_en_q = func.to_tsquery(ts_config, or_query_str) if or_query_str else None
            or_simple_q = func.to_tsquery("simple", or_query_str) if or_query_str else None

            strict_match_cond = (
                DocumentChunk.search_tsv.op("@@")(strict_q)
                if strict_q is not None
                else false()
            )
            or_en_cond = (
                DocumentChunk.search_tsv.op("@@")(or_en_q) if or_en_q is not None else false()
            )
            or_simple_cond = (
                DocumentChunk.search_tsv.op("@@")(or_simple_q)
                if or_simple_q is not None
                else false()
            )

            id_meta_conditions = []
            id_text_conditions = []
            snap_id_expr = func.coalesce(
                DocumentChunk.metadata_snapshot["doc_identifier"].astext, ""
            )
            norm_snap_expr = func.replace(func.replace(func.upper(snap_id_expr), "-", ""), " ", "")
            for ident in ident_list:
                norm_ident = _normalize_id(ident)
                if norm_ident:
                    id_meta_conditions.append(norm_snap_expr == norm_ident)
                id_meta_conditions.append(snap_id_expr.ilike(f"%{ident}%"))
                id_text_conditions.append(DocumentChunk.chunk_text.ilike(f"%{ident}%"))

            exact_meta_cond = or_(*id_meta_conditions) if id_meta_conditions else false()
            exact_text_cond = or_(*id_text_conditions) if id_text_conditions else false()

            match_filter = or_(
                strict_match_cond,
                or_en_cond,
                or_simple_cond,
                exact_meta_cond,
                exact_text_cond,
            )

            strict_score = (
                func.coalesce(func.ts_rank_cd(DocumentChunk.search_tsv, strict_q), 0.0) * 2.0
                if strict_q is not None
                else 0.0
            )
            or_en_score = (
                func.coalesce(func.ts_rank_cd(DocumentChunk.search_tsv, or_en_q), 0.0)
                if or_en_q is not None
                else 0.0
            )
            or_simple_score = (
                func.coalesce(func.ts_rank_cd(DocumentChunk.search_tsv, or_simple_q), 0.0) * 0.75
                if or_simple_q is not None
                else 0.0
            )
            exact_meta_bonus = case((exact_meta_cond, 20.0), else_=0.0)
            exact_text_bonus = case((exact_text_cond, 15.0), else_=0.0)

            kw_score = (
                strict_score + or_en_score + or_simple_score + exact_meta_bonus + exact_text_bonus
            ).label("keyword_score")

            pg_stmt = (
                stmt.where(match_filter)
                .add_columns(kw_score)
                .order_by(kw_score.desc(), DocumentChunk.id.asc())
                .limit(top_k)
            )
            rows = self.db.execute(pg_stmt).all()
            results: list[tuple[DocumentChunk, float, list[str]]] = []
            for ch, score in rows:
                s = float(score or 0.0)
                if s <= 0.0:
                    continue
                ev = _extract_matching_evidence(ch, query, ident_list)
                results.append((ch, round(s, 6), ev))
            return results

        # SQLite unit-test fallback: token frequency + identifier bonus
        candidates = [
            ch for ch in self.db.scalars(stmt).all() if self._matches_sqlite_snapshot(ch, resolved)
        ]
        scored: list[tuple[DocumentChunk, float, list[str]]] = []
        for ch in candidates:
            snap = ch.metadata_snapshot or {}
            snap_id = str(snap.get("doc_identifier") or "")
            haystack = (
                f"{snap_id} {snap.get('revision_number') or ''} "
                f"{snap.get('title') or ''} {snap.get('organization') or ''} "
                f"{ch.chunk_text or ''}"
            ).lower()
            hits = sum(1 for tok in tokens if tok in haystack)
            score = float(hits) / max(1, len(tokens))
            norm_snap_id = _normalize_id(snap_id) if snap_id else ""
            for ident in ident_list:
                norm_ident = _normalize_id(ident)
                if norm_ident and norm_snap_id == norm_ident:
                    score += 20.0
                elif ident.lower() in (ch.chunk_text or "").lower():
                    score += 15.0
            if score > 0.0:
                ev = _extract_matching_evidence(ch, query, ident_list)
                scored.append((ch, round(score, 6), ev))

        scored.sort(key=lambda item: (-item[1], str(item[0].id)))
        return scored[:top_k]


class RAGQueryRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_trace(
        self,
        *,
        workspace_id: uuid.UUID,
        message_id: uuid.UUID | None,
        strategy: str,
        applied_filters: dict[str, Any],
        inferred_filters: dict[str, Any],
        stage_latencies: dict[str, float],
        candidate_counts: dict[str, int],
        model_versions: dict[str, Any],
        ranking_comparison: list[dict[str, Any]],
        excluded_candidates: list[dict[str, Any]],
        fallback_used: bool,
        warnings: list[str],
        errors: list[str],
    ) -> RetrievalTrace:
        trace = RetrievalTrace(
            workspace_id=workspace_id,
            message_id=message_id,
            strategy=strategy,
            applied_filters=applied_filters,
            inferred_filters=inferred_filters,
            stage_latencies=stage_latencies,
            candidate_counts=candidate_counts,
            model_versions=model_versions,
            ranking_comparison=ranking_comparison,
            excluded_candidates=excluded_candidates,
            fallback_used=fallback_used,
            warnings=warnings,
            errors=errors,
        )
        self.db.add(trace)
        self.db.flush()
        return trace

    def create_single_turn_interaction(
        self,
        *,
        workspace_id: uuid.UUID,
        question: str,
        metadata_filters: dict[str, Any],
        answer: str,
        answer_status: str,
        structured_response: dict[str, Any],
        retrieved_chunk_ids: list[str],
        retrieval_config: dict[str, Any],
        embedding_model: str,
        embedding_version: str,
        llm_provider: str | None,
        llm_model: str | None,
        retrieval_latency_ms: float,
        generation_latency_ms: float,
        token_usage: dict[str, Any],
        error_message: str | None,
        citations_data: list[dict[str, Any]],
        verification_summary: dict[str, Any] | None = None,
        original_answer: str | None = None,
        trace_payload: dict[str, Any] | None = None,
    ) -> tuple[Conversation, Message, list[Citation], RetrievalTrace | None]:
        conv = Conversation(
            workspace_id=workspace_id,
            title=question[:200],
            metadata_filters=metadata_filters,
        )
        self.db.add(conv)
        self.db.flush()

        user_msg = Message(
            conversation_id=conv.id,
            workspace_id=workspace_id,
            role="user",
            content=question,
            answer_status="submitted",
            retrieval_config=retrieval_config,
        )
        self.db.add(user_msg)

        assistant_msg = Message(
            conversation_id=conv.id,
            workspace_id=workspace_id,
            role="assistant",
            content=answer,
            answer_status=answer_status,
            structured_response=structured_response,
            retrieved_chunk_ids=retrieved_chunk_ids,
            retrieval_config=retrieval_config,
            embedding_model=embedding_model,
            embedding_version=embedding_version,
            llm_provider=llm_provider,
            llm_model=llm_model,
            retrieval_latency_ms=retrieval_latency_ms,
            generation_latency_ms=generation_latency_ms,
            token_usage=token_usage,
            verification_summary=verification_summary or {},
            original_answer=original_answer,
            error_message=error_message,
        )
        self.db.add(assistant_msg)
        self.db.flush()

        created_citations: list[Citation] = []
        for c in citations_data:
            is_valid = c.get("verification_status", "valid_reference") == "valid_reference"
            cit = Citation(
                message_id=assistant_msg.id,
                workspace_id=workspace_id,
                document_id=c.get("document_id") if is_valid else None,
                segment_id=c.get("segment_id") if is_valid else None,
                chunk_id=c.get("chunk_id") if is_valid else None,
                start_page=c.get("start_page") if is_valid else None,
                end_page=c.get("end_page") if is_valid else None,
                quote=str(c.get("supporting_excerpt") or "")[:1000],
                verification_status=c.get("verification_status", "valid_reference"),
                claim_text=c.get("claim_text"),
                semantic_status=c.get("semantic_status", "verification_unavailable"),
                semantic_explanation=c.get("semantic_explanation"),
                deterministic_checks=c.get("deterministic_checks") or {},
            )
            self.db.add(cit)
            created_citations.append(cit)

        trace_obj: RetrievalTrace | None = None
        if trace_payload is not None:
            trace_obj = self.create_trace(
                workspace_id=workspace_id,
                message_id=assistant_msg.id,
                strategy=str(trace_payload.get("strategy", "vector")),
                applied_filters=trace_payload.get("applied_filters") or {},
                inferred_filters=trace_payload.get("inferred_filters") or {},
                stage_latencies=trace_payload.get("stage_latencies") or {},
                candidate_counts=trace_payload.get("candidate_counts") or {},
                model_versions=trace_payload.get("model_versions") or {},
                ranking_comparison=trace_payload.get("ranking_comparison") or [],
                excluded_candidates=trace_payload.get("excluded_candidates") or [],
                fallback_used=bool(trace_payload.get("fallback_used", False)),
                warnings=list(trace_payload.get("warnings") or []),
                errors=list(trace_payload.get("errors") or []),
            )

        self.db.flush()
        return conv, assistant_msg, created_citations, trace_obj

    def list_queries(
        self,
        workspace_id: uuid.UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Message], int]:
        base = select(Message).where(
            Message.workspace_id == workspace_id,
            Message.role == "assistant",
        )
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        stmt = (
            base.options(selectinload(Message.citations), selectinload(Message.retrieval_trace))
            .order_by(Message.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all()), int(total)

    def get_query_by_id(self, workspace_id: uuid.UUID, query_id: uuid.UUID) -> Message | None:
        stmt = (
            select(Message)
            .options(selectinload(Message.citations), selectinload(Message.retrieval_trace))
            .where(
                Message.id == query_id,
                Message.workspace_id == workspace_id,
                Message.role == "assistant",
            )
        )
        return self.db.scalar(stmt)

    def get_trace(self, workspace_id: uuid.UUID, trace_or_query_id: uuid.UUID) -> RetrievalTrace | None:
        stmt = select(RetrievalTrace).where(
            RetrievalTrace.workspace_id == workspace_id,
            or_(
                RetrievalTrace.id == trace_or_query_id,
                RetrievalTrace.message_id == trace_or_query_id,
            ),
        )
        return self.db.scalar(stmt)

    def list_traces(
        self,
        workspace_id: uuid.UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[RetrievalTrace], int]:
        base = select(RetrievalTrace).where(RetrievalTrace.workspace_id == workspace_id)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        stmt = base.order_by(RetrievalTrace.created_at.desc()).limit(limit).offset(offset)
        return list(self.db.scalars(stmt).all()), int(total)
