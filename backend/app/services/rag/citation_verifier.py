import re
import time
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.logging import get_logger
from app.schemas.rag import RAGCitationRead, RetrievedChunkRead, SemanticVerificationStatus
from app.services.llm.base import LLMProvider

logger = get_logger(__name__)

_VERIFICATION_SYSTEM_PROMPT = """You are an independent factual claim verifier.
Given cited <SOURCE> text excerpts and an AI answer's citations, assess whether each cited excerpt ACTUALLY supports its paired claim_text.

Rules:
- Judge ONLY from the provided <SOURCE> text. Never infer unstated compliance approvals or dates.
- Use "supported" only when the source explicitly entails every factual detail in claim_text.
- Use "partially_supported" when the core point matches but qualifier details, numbers, or dates are omitted or slightly inaccurate.
- Use "contradicted" when the source directly states conflicting numbers, dates, revision numbers, or conclusions.
- Use "unsupported" when the source does not contain evidence for the claim.
- Use "insufficient_evidence" when the cited excerpt is too fragmentary to verify."""


class ClaimVerificationItemDraft(BaseModel):
    citation_index: int
    claim_text: str = ""
    semantic_status: SemanticVerificationStatus
    explanation: str = ""


class BatchClaimVerificationDraft(BaseModel):
    items: list[ClaimVerificationItemDraft] = Field(default_factory=list)


_NUMBER_PAT = re.compile(r"(?<![A-Za-z0-9\-/])\d+(?:\.\d+)?%?(?![A-Za-z0-9\-/])")
_ISO_DATE_PAT = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_ID_PAT = re.compile(r"\b[A-Z]{2,8}(?:-[A-Z0-9]{1,10}){1,4}\b")


def _normalize_token(v: str) -> str:
    return re.sub(r"[\s\-]+", "", v.upper())


def run_deterministic_checks(claim_text: str, quote: str, source_text: str) -> dict[str, Any]:
    """Verify exact numeric values, ISO dates, identifiers, and lexical overlap deterministically."""
    raw_probe = f"{claim_text} {quote}".strip()
    # Strip prompt citation tags like [SRC-1] so they are never misclassified as document IDs
    probe = re.sub(r"\[?\bSRC-\d+\b\]?", " ", raw_probe)
    src_lower = source_text.lower()
    src_norm = _normalize_token(source_text)

    numbers = sorted(set(_NUMBER_PAT.findall(probe)))
    dates = sorted(set(_ISO_DATE_PAT.findall(probe)))
    identifiers = sorted(set(_ID_PAT.findall(probe.upper())))

    matched_numbers = [n for n in numbers if n in source_text]
    unmatched_numbers = [n for n in numbers if n not in source_text]

    matched_dates = [d for d in dates if d in source_text]
    unmatched_dates = [d for d in dates if d not in source_text]

    matched_ids = [
        ident for ident in identifiers if ident.lower() in src_lower or _normalize_token(ident) in src_norm
    ]
    unmatched_ids = [ident for ident in identifiers if ident not in matched_ids]

    clean_quote = " ".join(quote.lower().split())
    clean_src = " ".join(src_lower.split())
    quote_substring_match = bool(clean_quote and len(clean_quote) >= 12 and clean_quote in clean_src)

    probe_words = {w for w in re.findall(r"[a-z0-9]{3,}", probe.lower())}
    src_words = {w for w in re.findall(r"[a-z0-9]{3,}", src_lower)}
    overlap = round(len(probe_words & src_words) / max(1, len(probe_words)), 3)

    return {
        "matched_numbers": matched_numbers,
        "unmatched_numbers": unmatched_numbers,
        "matched_dates": matched_dates,
        "unmatched_dates": unmatched_dates,
        "matched_identifiers": matched_ids,
        "unmatched_identifiers": unmatched_ids,
        "quote_substring_match": quote_substring_match,
        "token_overlap_ratio": overlap,
    }


def _extract_sentences(answer: str) -> list[str]:
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+", answer.strip()) if s.strip()]
    return parts


def _match_claim_sentence(answer_sentences: list[str], quote: str, fallback_answer: str) -> str:
    if not answer_sentences:
        return fallback_answer[:300]
    q_words = {w for w in re.findall(r"[a-z0-9]{3,}", quote.lower())}
    if not q_words:
        return answer_sentences[0][:300]
    best_sent = answer_sentences[0]
    best_overlap = -1.0
    for sent in answer_sentences:
        s_words = {w for w in re.findall(r"[a-z0-9]{3,}", sent.lower())}
        if not s_words:
            continue
        score = len(q_words & s_words) / max(1, len(q_words | s_words))
        if score > best_overlap:
            best_overlap = score
            best_sent = sent
    return best_sent[:350]


@dataclass
class VerificationOutcome:
    citations: list[RAGCitationRead]
    summary: dict[str, Any] = field(default_factory=dict)
    verification_latency_ms: float = 0.0
    warnings: list[str] = field(default_factory=list)


class CitationVerifier:
    """
    Claim-level semantic & deterministic citation verification.
    Never equates a valid chunk_id reference with proof of semantic entailment.
    """

    def __init__(self, settings: Settings, llm_provider: LLMProvider | None = None) -> None:
        self.settings = settings
        self.llm_provider = llm_provider

    def verify(
        self,
        *,
        question: str,
        answer: str,
        citations: list[RAGCitationRead],
        chunk_id_to_source: dict[str, RetrievedChunkRead],
        mode: str | None = None,
    ) -> VerificationOutcome:
        t0 = time.perf_counter()
        active_mode = mode or self.settings.SEMANTIC_VERIFICATION_MODE
        warnings: list[str] = []

        if not citations:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return VerificationOutcome(
                citations=[],
                summary={
                    "mode": active_mode,
                    "total_citations": 0,
                    "valid_structural_count": 0,
                    "invalid_structural_count": 0,
                    "status_counts": {},
                    "overall_status": "no_citations",
                    "contradiction_detected": False,
                    "unsupported_claims": 0,
                    "verification_latency_ms": latency_ms,
                },
                verification_latency_ms=latency_ms,
                warnings=warnings,
            )

        sentences = _extract_sentences(answer)
        det_by_idx: dict[int, dict[str, Any]] = {}
        valid_indices: list[int] = []

        for idx, cit in enumerate(citations):
            if cit.verification_status != "valid_reference" or not cit.chunk_id:
                cit.claim_text = cit.claim_text or _match_claim_sentence(
                    sentences, cit.supporting_excerpt, answer
                )
                cit.semantic_status = "unsupported"
                cit.semantic_explanation = (
                    "Rejected citation: referenced chunk_id was not present in the retrieved workspace context."
                )
                cit.deterministic_checks = {}
                continue

            src = chunk_id_to_source.get(str(cit.chunk_id))
            if src is None:
                cit.semantic_status = "verification_unavailable"
                cit.semantic_explanation = "Source chunk text missing during verification."
                continue

            claim = cit.claim_text or _match_claim_sentence(
                sentences, cit.supporting_excerpt, answer
            )
            cit.claim_text = claim
            det = run_deterministic_checks(claim, cit.supporting_excerpt, src.text)
            det_by_idx[idx] = det
            cit.deterministic_checks = det
            valid_indices.append(idx)

        llm_verdicts: dict[int, ClaimVerificationItemDraft] = {}
        if active_mode == "hybrid" and valid_indices and self.llm_provider is not None:
            try:
                blocks: list[str] = []
                for idx in valid_indices:
                    cit = citations[idx]
                    src = chunk_id_to_source[str(cit.chunk_id)]
                    blocks.append(
                        f"Citation #{idx}:\n"
                        f"- claim_text: {cit.claim_text}\n"
                        f"- quoted_excerpt: {cit.supporting_excerpt}\n"
                        f"<SOURCE>{src.text[:1800]}</SOURCE>"
                    )
                prompt = (
                    f"User Question: {question}\n\n"
                    f"Full Answer: {answer}\n\n"
                    f"Citations to Verify:\n" + "\n\n".join(blocks)
                )
                gen = self.llm_provider.generate_structured(
                    prompt,
                    system_prompt=_VERIFICATION_SYSTEM_PROMPT,
                    response_schema=BatchClaimVerificationDraft,
                )
                for item in gen.parsed.items:
                    llm_verdicts[item.citation_index] = item
            except Exception as exc:
                warnings.append(
                    f"LLM semantic citation verification unavailable ({exc}); "
                    "fell back to deterministic fact checks."
                )
                logger.warning(
                    "LLM semantic verification failed; using deterministic checks",
                    extra={"extra_fields": {"error": str(exc)}},
                )
        elif active_mode == "hybrid" and valid_indices and self.llm_provider is None:
            warnings.append(
                "No LLM provider available for semantic verification; ran deterministic checks only."
            )

        for idx in valid_indices:
            cit = citations[idx]
            det = det_by_idx[idx]

            if active_mode == "disabled":
                cit.semantic_status = "verification_unavailable"
                cit.semantic_explanation = "Semantic verification disabled by request configuration."
                continue

            llm_item = llm_verdicts.get(idx)
            unmatched_facts = (
                len(det["unmatched_numbers"])
                + len(det["unmatched_dates"])
                + len(det["unmatched_identifiers"])
            )

            if llm_item is not None:
                status = llm_item.semantic_status
                explanation = llm_item.explanation or "Evaluated against cited chunk."
                if status == "supported" and unmatched_facts > 0:
                    status = "partially_supported"
                    explanation += (
                        " Deterministic check flagged unmatched numbers/dates/identifiers "
                        f"(numbers={det['unmatched_numbers']}, dates={det['unmatched_dates']}, "
                        f"ids={det['unmatched_identifiers']})."
                    )
                cit.semantic_status = status
                cit.semantic_explanation = explanation
            else:
                # Deterministic fallback evaluation
                overlap = det["token_overlap_ratio"]
                if unmatched_facts > 0 and overlap < 0.25:
                    cit.semantic_status = "unsupported"
                    cit.semantic_explanation = (
                        "Deterministic check found low lexical overlap and unmatched structured facts "
                        "(semantic LLM verifier unavailable)."
                    )
                elif unmatched_facts > 0:
                    cit.semantic_status = "partially_supported"
                    cit.semantic_explanation = (
                        "Deterministic check matched core context but flagged unmatched numbers/dates/identifiers."
                    )
                elif det["quote_substring_match"] or overlap >= 0.45:
                    cit.semantic_status = "supported"
                    cit.semantic_explanation = (
                        "Deterministic lexical and structured fact checks align with cited chunk."
                    )
                elif overlap >= 0.2:
                    cit.semantic_status = "partially_supported"
                    cit.semantic_explanation = (
                        "Moderate lexical overlap with cited chunk; full semantic entailment not confirmed."
                    )
                else:
                    cit.semantic_status = "verification_unavailable"
                    cit.semantic_explanation = (
                        "Low lexical overlap and LLM semantic verifier unavailable; requires human review."
                    )

        # Cross-source contradiction hint when distinct retrieved documents report differing identifiers/numbers
        status_counts: dict[str, int] = {}
        for c in citations:
            status_counts[c.semantic_status] = status_counts.get(c.semantic_status, 0) + 1

        contradiction_detected = status_counts.get("contradicted", 0) > 0
        unsupported_count = status_counts.get("unsupported", 0)
        partial_count = status_counts.get("partially_supported", 0)
        supported_count = status_counts.get("supported", 0)
        valid_structural = sum(1 for c in citations if c.verification_status == "valid_reference")
        invalid_structural = len(citations) - valid_structural

        if contradiction_detected:
            overall = "contradicted_claims_detected"
        elif unsupported_count > 0 or invalid_structural > 0:
            overall = "contains_unsupported_claims"
        elif partial_count > 0:
            overall = "partially_supported"
        elif supported_count == len(citations):
            overall = "all_citations_supported"
        else:
            overall = "verification_unavailable"

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        summary = {
            "mode": active_mode,
            "total_citations": len(citations),
            "valid_structural_count": valid_structural,
            "invalid_structural_count": invalid_structural,
            "status_counts": status_counts,
            "overall_status": overall,
            "contradiction_detected": contradiction_detected,
            "unsupported_claims": unsupported_count + invalid_structural,
            "verification_latency_ms": latency_ms,
        }
        return VerificationOutcome(
            citations=citations,
            summary=summary,
            verification_latency_ms=latency_ms,
            warnings=warnings,
        )
