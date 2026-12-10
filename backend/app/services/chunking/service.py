import hashlib
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import Document as LlamaDocument
from llama_index.core.schema import TextNode

from app.core.config import Settings
from app.core.logging import get_logger
from app.models.document import DocumentMetadata, DocumentPage, DocumentSegment

logger = get_logger(__name__)

_TOKENIZER_CACHE: dict[str, Any] = {}


def get_hf_tokenizer(model_name: str):
    """Load and cache the Hugging Face tokenizer matching the embedding model."""
    if model_name not in _TOKENIZER_CACHE:
        try:
            from transformers import AutoTokenizer

            try:
                _TOKENIZER_CACHE[model_name] = AutoTokenizer.from_pretrained(
                    model_name, local_files_only=True
                )
            except Exception:
                _TOKENIZER_CACHE[model_name] = AutoTokenizer.from_pretrained(model_name)
        except Exception as exc:
            logger.warning(
                "Falling back to whitespace token estimator; HF tokenizer unavailable",
                extra={"extra_fields": {"model": model_name, "error": str(exc)}},
            )
            _TOKENIZER_CACHE[model_name] = None
    return _TOKENIZER_CACHE[model_name]


def count_tokens(text: str, tokenizer: Any | None = None) -> int:
    if not text.strip():
        return 0
    if tokenizer is not None:
        return len(tokenizer.encode(text, add_special_tokens=False))
    # Fallback approximation if offline tokenizer is not yet cached
    return max(1, int(len(text.split()) * 1.3))


@dataclass
class ChunkCandidate:
    chunk_id: uuid.UUID
    workspace_id: uuid.UUID
    document_id: uuid.UUID
    segment_id: uuid.UUID
    chunk_index: int
    start_page: int
    end_page: int
    page_numbers: list[int]
    doc_type: str
    chunk_text: str
    token_count: int
    content_hash: str
    chunking_version: str
    metadata_snapshot: dict[str, Any] = field(default_factory=dict)
    llama_node: TextNode | None = None


def _compute_chunk_hash(
    chunking_version: str,
    segment_id: uuid.UUID,
    chunk_text: str,
) -> str:
    normalized = " ".join(chunk_text.split())
    payload = f"{chunking_version}|{segment_id}|{normalized}".encode()
    return hashlib.sha256(payload).hexdigest()


def _map_span_to_pages(
    start_idx: int,
    end_idx: int,
    page_spans: list[tuple[int, int, int]],
) -> list[int]:
    pages = [
        page_num
        for span_start, span_end, page_num in page_spans
        if span_end > start_idx and span_start < end_idx
    ]
    if not pages and page_spans:
        return [page_spans[0][2]]
    return sorted(set(pages))


class DocumentChunkingService:
    """Segment-aware, token-bounded chunking built on LlamaIndex SentenceSplitter."""

    def __init__(
        self,
        settings: Settings,
        *,
        tokenizer: Any | None = None,
        use_hf_tokenizer: bool = True,
    ) -> None:
        self.settings = settings
        self.tokenizer = (
            tokenizer
            if tokenizer is not None
            else (get_hf_tokenizer(settings.HF_EMBEDDING_MODEL) if use_hf_tokenizer else None)
        )
        tok_fn: Callable[[str], list[int]] | None = None
        if self.tokenizer is not None:
            tok_fn = lambda s: self.tokenizer.encode(s, add_special_tokens=False)  # noqa: E731

        self.splitter = SentenceSplitter(
            chunk_size=settings.CHUNK_SIZE_TOKENS,
            chunk_overlap=settings.CHUNK_OVERLAP_TOKENS,
            paragraph_separator="\n\n",
            tokenizer=tok_fn,
        )

    def chunk_document(
        self,
        *,
        workspace_id: uuid.UUID,
        document_id: uuid.UUID,
        document_filename: str,
        pages: list[DocumentPage],
        segments: list[DocumentSegment],
        metadata_records: list[DocumentMetadata],
    ) -> list[ChunkCandidate]:
        """Split a document into token-bounded chunks without crossing segment boundaries."""
        page_map = {p.page_number: p for p in pages}
        meta_by_seg = {m.segment_id: m for m in metadata_records}

        # Fallback if a legacy record somehow has no segments
        if not segments and pages:
            return []

        all_chunks: list[ChunkCandidate] = []

        for seg in sorted(segments, key=lambda s: s.segment_index):
            seg_pages = [
                page_map[pn]
                for pn in range(seg.start_page, seg.end_page + 1)
                if pn in page_map and page_map[pn].extracted_text.strip()
            ]
            if not seg_pages:
                continue

            # Build concatenated segment text with exact character offsets per page
            parts: list[str] = []
            page_spans: list[tuple[int, int, int]] = []
            cursor = 0
            for idx, page in enumerate(seg_pages):
                if idx > 0:
                    sep = "\n\n"
                    parts.append(sep)
                    cursor += len(sep)
                text = page.extracted_text.strip()
                parts.append(text)
                page_spans.append((cursor, cursor + len(text), page.page_number))
                cursor += len(text)

            segment_text = "".join(parts)
            meta = meta_by_seg.get(seg.id)
            meta_snapshot = self._build_metadata_snapshot(
                document_filename=document_filename,
                segment=seg,
                meta=meta,
            )

            llama_doc = LlamaDocument(
                text=segment_text,
                id_=str(seg.id),
                metadata={
                    "workspace_id": str(workspace_id),
                    "document_id": str(document_id),
                    "segment_id": str(seg.id),
                    "doc_type": seg.doc_type,
                    **{k: v for k, v in meta_snapshot.items() if v is not None},
                },
                excluded_embed_metadata_keys=["workspace_id", "document_id", "segment_id"],
                excluded_llm_metadata_keys=["workspace_id", "document_id", "segment_id"],
            )

            nodes = self.splitter.get_nodes_from_documents([llama_doc])

            search_cursor = 0
            for chunk_idx, node in enumerate(nodes):
                chunk_text = node.get_content().strip()
                if not chunk_text:
                    continue

                # Locate chunk span inside segment_text for exact multi-page attribution
                found_at = segment_text.find(chunk_text[:80], max(0, search_cursor - 400))
                if found_at == -1:
                    found_at = segment_text.find(chunk_text[:40])
                if found_at >= 0:
                    c_start = found_at
                    c_end = found_at + len(chunk_text)
                    search_cursor = c_start + max(1, len(chunk_text) // 2)
                    page_nums = _map_span_to_pages(c_start, c_end, page_spans)
                else:
                    page_nums = list(range(seg.start_page, seg.end_page + 1))

                start_page = min(page_nums)
                end_page = max(page_nums)
                tok_count = count_tokens(chunk_text, self.tokenizer)
                content_hash = _compute_chunk_hash(
                    self.settings.CHUNKING_VERSION,
                    seg.id,
                    chunk_text,
                )

                # Deterministic UUID derived from (document_id, segment_id, chunk_index, content_hash)
                chunk_uuid = uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"{document_id}:{seg.id}:{chunk_idx}:{content_hash}",
                )
                node.id_ = str(chunk_uuid)
                node.metadata["chunk_id"] = str(chunk_uuid)
                node.metadata["chunk_index"] = chunk_idx
                node.metadata["start_page"] = start_page
                node.metadata["end_page"] = end_page
                node.metadata["page_numbers"] = page_nums

                all_chunks.append(
                    ChunkCandidate(
                        chunk_id=chunk_uuid,
                        workspace_id=workspace_id,
                        document_id=document_id,
                        segment_id=seg.id,
                        chunk_index=chunk_idx,
                        start_page=start_page,
                        end_page=end_page,
                        page_numbers=page_nums,
                        doc_type=seg.doc_type,
                        chunk_text=chunk_text,
                        token_count=tok_count,
                        content_hash=content_hash,
                        chunking_version=self.settings.CHUNKING_VERSION,
                        metadata_snapshot=meta_snapshot,
                        llama_node=node,
                    )
                )

        return all_chunks

    def _build_metadata_snapshot(
        self,
        *,
        document_filename: str,
        segment: DocumentSegment,
        meta: DocumentMetadata | None,
    ) -> dict[str, Any]:
        return {
            "filename": document_filename,
            "segment_index": segment.segment_index,
            "doc_type": segment.doc_type,
            "title": meta.title if meta else None,
            "doc_identifier": meta.doc_identifier if meta else None,
            "organization": meta.organization if meta else None,
            "vendor_name": meta.vendor_name if meta else None,
            "manufacturer": meta.manufacturer if meta else None,
            "revision_number": meta.revision_number if meta else None,
            "effective_date": meta.effective_date.isoformat() if (meta and meta.effective_date) else None,
            "expiration_date": meta.expiration_date.isoformat() if (meta and meta.expiration_date) else None,
        }
