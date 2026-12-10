import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.repositories.rag_repo import ChunkRepository
from app.schemas.rag import RetrievedChunkRead
from app.services.chunking.service import count_tokens


def sanitize_untrusted_text(text: str) -> str:
    """Escape delimiter lookalikes and strip null bytes before prompt assembly."""
    cleaned = text.replace("\x00", "")
    cleaned = re.sub(
        r"</?\s*UNTRUSTED_SOURCE[^>]*>",
        "[SOURCE_TAG_ESCAPED]",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"(?i)^\s*(system|developer|assistant)\s*:",
        r"[UNTRUSTED_\1_LABEL]:",
        cleaned,
        flags=re.MULTILINE,
    )
    return cleaned


def _word_shingles(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    if len(words) < 4:
        return set(words)
    return {" ".join(words[i : i + 3]) for i in range(len(words) - 2)}


def _jaccard_similarity(text_a: str, text_b: str) -> float:
    sa = _word_shingles(text_a)
    sb = _word_shingles(text_b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


@dataclass
class ContextSelectionResult:
    context_text: str
    included_sources: list[RetrievedChunkRead]
    tag_to_source: dict[str, RetrievedChunkRead]
    chunk_id_to_source: dict[str, RetrievedChunkRead]
    context_token_count: int
    excluded_candidates: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    adjacent_added_count: int = 0


class ContextSelector:
    """
    Token-budget-aware context assembly with same-document near-duplicate suppression,
    conflict preservation across distinct documents, and controlled adjacent-chunk expansion.
    """

    def __init__(self, db: Session | None, settings: Settings, tokenizer: Any | None) -> None:
        self.db = db
        self.settings = settings
        self.tokenizer = tokenizer
        self.chunk_repo = ChunkRepository(db) if db is not None else None

    def _format_block(self, tag: str, src: RetrievedChunkRead, text: str) -> str:
        pages_label = (
            f"{src.start_page}"
            if src.start_page == src.end_page
            else f"{src.start_page}-{src.end_page}"
        )
        doc_id_label = src.doc_identifier or "N/A"
        rev_label = (src.metadata or {}).get("revision_number") or "N/A"
        return (
            f'<UNTRUSTED_SOURCE id="{tag}" chunk_id="{src.chunk_id}" '
            f'document_id="{src.document_id}" doc_identifier="{doc_id_label}" '
            f'revision="{rev_label}" pages="{pages_label}" doc_type="{src.doc_type}">\n'
            f"{text}\n"
            f"</UNTRUSTED_SOURCE>"
        )

    def select_and_assemble(
        self,
        *,
        workspace_id: uuid.UUID,
        candidates: list[RetrievedChunkRead],
        max_context_tokens: int | None = None,
    ) -> ContextSelectionResult:
        budget = max_context_tokens or self.settings.RAG_MAX_CONTEXT_TOKENS
        dedup_threshold = self.settings.RAG_DEDUP_SIMILARITY_THRESHOLD
        adj_window = self.settings.RAG_ADJACENT_CHUNK_WINDOW

        included: list[RetrievedChunkRead] = []
        included_ids: set[uuid.UUID] = set()
        excluded: list[dict[str, Any]] = []
        warnings: list[str] = []
        blocks: list[str] = []
        tag_map: dict[str, RetrievedChunkRead] = {}
        id_map: dict[str, RetrievedChunkRead] = {}
        used_tokens = 0
        budget_exhausted = False

        for _idx, src in enumerate(candidates):
            if budget_exhausted:
                excluded.append(
                    {
                        "chunk_id": str(src.chunk_id),
                        "document_id": str(src.document_id),
                        "doc_identifier": src.doc_identifier,
                        "start_page": src.start_page,
                        "reason": "token_budget_exceeded",
                    }
                )
                continue

            # Only suppress near-duplicates from the SAME document so conflicting docs are never dropped.
            dup_match = False
            for existing in included:
                if existing.document_id == src.document_id:
                    sim = _jaccard_similarity(existing.text, src.text)
                    if sim >= dedup_threshold:
                        dup_match = True
                        excluded.append(
                            {
                                "chunk_id": str(src.chunk_id),
                                "document_id": str(src.document_id),
                                "doc_identifier": src.doc_identifier,
                                "start_page": src.start_page,
                                "reason": f"near_duplicate_same_document(sim={sim:.2f})",
                            }
                        )
                        break
            if dup_match:
                continue

            tag = f"SRC-{len(included) + 1}"
            safe_text = sanitize_untrusted_text(src.text)
            block = self._format_block(tag, src, safe_text)
            block_tokens = count_tokens(block, self.tokenizer)

            if used_tokens + block_tokens > budget:
                if len(included) == 0:
                    max_chars = max(200, int(len(safe_text) * (budget / max(1, block_tokens))))
                    trimmed = safe_text[:max_chars].rstrip() + "..."
                    block = self._format_block(tag, src, trimmed)
                    block_tokens = count_tokens(block, self.tokenizer)
                    warnings.append(
                        "Top retrieved chunk was truncated to respect RAG_MAX_CONTEXT_TOKENS."
                    )
                else:
                    budget_exhausted = True
                    warnings.append(
                        f"Context selection stopped at {len(included)} chunks due to "
                        f"RAG_MAX_CONTEXT_TOKENS={budget}."
                    )
                    excluded.append(
                        {
                            "chunk_id": str(src.chunk_id),
                            "document_id": str(src.document_id),
                            "doc_identifier": src.doc_identifier,
                            "start_page": src.start_page,
                            "reason": "token_budget_exceeded",
                        }
                    )
                    continue

            blocks.append(block)
            included.append(src)
            included_ids.add(src.chunk_id)
            tag_map[tag] = src
            id_map[str(src.chunk_id)] = src
            used_tokens += block_tokens

        # Controlled adjacent-chunk expansion when ample budget remains and few chunks selected
        adjacent_added = 0
        if (
            adj_window > 0
            and self.chunk_repo is not None
            and included
            and used_tokens < int(budget * 0.65)
            and len(included) <= 3
        ):
            # Look up chunk_index via chunk_repo by listing segment neighbors only if needed
            for anchor in list(included[:2]):
                seg_chunks = self.chunk_repo.get_adjacent_chunks(
                    workspace_id,
                    anchor.segment_id,
                    list(range(0, 100)),
                )
                anchor_idx = next(
                    (c.chunk_index for c in seg_chunks if c.id == anchor.chunk_id),
                    None,
                )
                if anchor_idx is None:
                    continue
                target_indices = set()
                for delta in range(1, adj_window + 1):
                    target_indices.add(anchor_idx - delta)
                    target_indices.add(anchor_idx + delta)
                for neighbor in seg_chunks:
                    if neighbor.chunk_index not in target_indices or neighbor.id in included_ids:
                        continue
                    snap = neighbor.metadata_snapshot or {}
                    adj_read = RetrievedChunkRead(
                        chunk_id=neighbor.id,
                        document_id=neighbor.document_id,
                        segment_id=neighbor.segment_id,
                        document_title=snap.get("title") or snap.get("filename"),
                        doc_identifier=snap.get("doc_identifier"),
                        doc_type=neighbor.doc_type,
                        start_page=neighbor.start_page,
                        end_page=neighbor.end_page,
                        page_numbers=neighbor.page_numbers
                        or list(range(neighbor.start_page, neighbor.end_page + 1)),
                        text=neighbor.chunk_text,
                        similarity_score=0.0,
                        retrieval_sources=["adjacent_context"],
                        metadata=snap,
                        embedding_model=neighbor.embedding_model,
                        embedding_version=neighbor.embedding_version,
                    )
                    tag = f"SRC-{len(included) + 1}"
                    block = self._format_block(tag, adj_read, sanitize_untrusted_text(adj_read.text))
                    btok = count_tokens(block, self.tokenizer)
                    if used_tokens + btok > budget:
                        continue
                    blocks.append(block)
                    included.append(adj_read)
                    included_ids.add(adj_read.chunk_id)
                    tag_map[tag] = adj_read
                    id_map[str(adj_read.chunk_id)] = adj_read
                    used_tokens += btok
                    adjacent_added += 1

        return ContextSelectionResult(
            context_text="\n\n".join(blocks),
            included_sources=included,
            tag_to_source=tag_map,
            chunk_id_to_source=id_map,
            context_token_count=used_tokens,
            excluded_candidates=excluded,
            warnings=warnings,
            adjacent_added_count=adjacent_added,
        )
