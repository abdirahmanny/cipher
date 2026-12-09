import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SegmentBoundary:
    segment_index: int
    start_page: int
    end_page: int
    boundary_confidence: float
    boundary_evidence: list[dict[str, Any]] = field(default_factory=list)
    needs_review: bool = False


_PAGE_RESET_PATTERNS = [
    re.compile(r"\bpage\s+1\s*(?:of|/)\s*\d+\b", re.IGNORECASE),
    re.compile(r"\bpg\.?\s*1\s*(?:of|/)\s*\d+\b", re.IGNORECASE),
    re.compile(r"^\s*[-–—]?\s*1\s*[-–—]?\s*$"),
    re.compile(r"^\s*1\s*/\s*\d+\s*$"),
]

_HEADER_DOC_PATTERNS = [
    re.compile(r"\bcertificate\s+of\s+analysis\b", re.IGNORECASE),
    re.compile(r"\bsupplier\s+data\s+form\b", re.IGNORECASE),
    re.compile(r"\bvendor\s+(?:qualification\s+)?certificate\b", re.IGNORECASE),
    re.compile(r"\b(?:regulatory\s+)?compliance\s+(?:form|declaration|statement)\b", re.IGNORECASE),
    re.compile(r"\b(?:batch\s+)?manufacturing\s+record\b", re.IGNORECASE),
    re.compile(r"\bgmp\s+certificate\b", re.IGNORECASE),
    re.compile(r"\bquality\s+agreement\b", re.IGNORECASE),
]

_TOP_ID_PATTERN = re.compile(
    r"(?:document\s*id|doc\.?\s*id|doc\.?\s*no\.?|certificate\s*no\.?|form\s*(?:id|no\.?)|record\s*id|reference\s*no\.?)\s*[:#]\s*([A-Z0-9][A-Z0-9._/-]{2,40})",
    re.IGNORECASE,
)

_COVER_LABEL_PATTERN = re.compile(
    r"^\s*(?:document\s*(?:id|title|type)|organization|vendor|supplier|manufacturer|effective\s*date|expiration\s*date|revision|approved\s*by)\s*:",
    re.IGNORECASE,
)

_CONTINUATION_PATTERN = re.compile(
    r"\b(?:continuation|appendix|continued|page\s+(?:[2-9]|\d{2,})\s*(?:of|/)\s*\d+)\b",
    re.IGNORECASE,
)


def _extract_top_doc_id(lines: list[str]) -> str | None:
    top_text = "\n".join(lines[:15])
    match = _TOP_ID_PATTERN.search(top_text)
    return match.group(1).strip().upper() if match else None


class SegmentationService:
    """Explainable heuristic splitter for detecting logical sub-documents in bundled PDFs."""

    def __init__(
        self,
        *,
        split_threshold: float = 0.65,
        review_low_threshold: float = 0.35,
    ) -> None:
        self.split_threshold = split_threshold
        self.review_low_threshold = review_low_threshold

    def segment_pages(self, pages: list[tuple[int, str]]) -> list[SegmentBoundary]:
        """Split ordered (page_number, text) pairs into logical segments."""
        if not pages:
            return []
        if len(pages) == 1:
            return [
                SegmentBoundary(
                    segment_index=1,
                    start_page=pages[0][0],
                    end_page=pages[0][0],
                    boundary_confidence=1.0,
                    boundary_evidence=[{"signal": "single_page_document", "page": pages[0][0]}],
                    needs_review=False,
                )
            ]

        segments: list[SegmentBoundary] = []
        current_start = pages[0][0]
        first_lines = [ln.strip() for ln in pages[0][1].splitlines() if ln.strip()]
        active_doc_id = _extract_top_doc_id(first_lines)
        current_evidence: list[dict[str, Any]] = [
            {"signal": "document_start", "page": current_start, "weight": 1.0}
        ]
        current_confidence = 1.0
        current_needs_review = False

        for idx in range(1, len(pages)):
            page_num, text = pages[idx]
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            top_lines = lines[:10]
            edge_lines = lines[:3] + lines[-3:] if len(lines) > 3 else lines

            score = 0.0
            signals: list[dict[str, Any]] = []

            # Signal 1: Page numbering reset
            for ln in edge_lines:
                if any(pat.search(ln) for pat in _PAGE_RESET_PATTERNS):
                    score += 0.45
                    signals.append(
                        {
                            "signal": "page_number_reset",
                            "page": page_num,
                            "weight": 0.45,
                            "detail": ln[:120],
                        }
                    )
                    break

            # Signal 2: Document type heading in top header zone
            top_block = "\n".join(top_lines)
            for pat in _HEADER_DOC_PATTERNS:
                m = pat.search(top_block)
                if m:
                    score += 0.40
                    signals.append(
                        {
                            "signal": "header_document_heading",
                            "page": page_num,
                            "weight": 0.40,
                            "detail": m.group(0),
                        }
                    )
                    break

            # Signal 3: Document identifier transition vs same-identifier continuation
            page_doc_id = _extract_top_doc_id(lines)
            if page_doc_id and active_doc_id:
                if page_doc_id != active_doc_id:
                    score += 0.45
                    signals.append(
                        {
                            "signal": "document_identifier_transition",
                            "page": page_num,
                            "weight": 0.45,
                            "detail": f"{active_doc_id} -> {page_doc_id}",
                        }
                    )
                else:
                    score -= 0.35
                    signals.append(
                        {
                            "signal": "same_document_identifier_continuation",
                            "page": page_num,
                            "weight": -0.35,
                            "detail": f"Maintains {active_doc_id}",
                        }
                    )

            # Signal 4: Repeated cover-page key-value metadata block
            cover_hits = sum(1 for ln in lines[:14] if _COVER_LABEL_PATTERN.search(ln))
            if cover_hits >= 3:
                score += 0.30
                signals.append(
                    {
                        "signal": "repeated_cover_metadata_block",
                        "page": page_num,
                        "weight": 0.30,
                        "detail": f"{cover_hits} cover metadata labels in top region",
                    }
                )

            # Continuation marker check (e.g. "CONTINUATION", "Page 2 of 2")
            has_continuation = bool(
                _CONTINUATION_PATTERN.search(top_block)
                or any(_CONTINUATION_PATTERN.search(ln) for ln in edge_lines)
            )
            has_page_reset = any(s["signal"] == "page_number_reset" for s in signals)

            # An explicit continuation page (e.g., Page 2 of 2 / CONTINUATION) without a page
            # number reset belongs to the active document; preserve any ID transition as evidence.
            if has_continuation and not has_page_reset:
                signals.append(
                    {
                        "signal": "continuation_marker",
                        "page": page_num,
                        "weight": 0.0,
                        "detail": "Explicit continuation or page >= 2 marker; keeping within active segment",
                    }
                )
                current_evidence.extend(signals)
                continue

            score = max(0.0, min(1.0, round(score, 3)))

            if score >= self.review_low_threshold:
                is_ambiguous = score < self.split_threshold
                if is_ambiguous:
                    signals.append(
                        {
                            "signal": "ambiguous_boundary_flagged_for_review",
                            "page": page_num,
                            "weight": 0.0,
                            "detail": f"Boundary score {score} below confident threshold {self.split_threshold}",
                        }
                    )
                # Close previous segment
                segments.append(
                    SegmentBoundary(
                        segment_index=len(segments) + 1,
                        start_page=current_start,
                        end_page=pages[idx - 1][0],
                        boundary_confidence=current_confidence,
                        boundary_evidence=current_evidence,
                        needs_review=current_needs_review,
                    )
                )
                # Start new segment
                current_start = page_num
                current_confidence = score
                current_evidence = signals
                current_needs_review = is_ambiguous
                if page_doc_id:
                    active_doc_id = page_doc_id
            else:
                if page_doc_id and not active_doc_id:
                    active_doc_id = page_doc_id
                if score > 0.0:
                    current_evidence.extend(signals)

        # Finalize trailing segment
        segments.append(
            SegmentBoundary(
                segment_index=len(segments) + 1,
                start_page=current_start,
                end_page=pages[-1][0],
                boundary_confidence=current_confidence,
                boundary_evidence=current_evidence,
                needs_review=current_needs_review,
            )
        )
        return segments
