import json
import re
import time
from typing import TypeVar

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.core.exceptions import ProcessingError
from app.services.llm.base import LLMGenerationResult, LLMProvider

T = TypeVar("T", bound=BaseModel)

_SOURCE_BLOCK_RE = re.compile(
    r'<UNTRUSTED_SOURCE\s+id="([^"]+)"\s+chunk_id="([^"]+)"[^>]*>\n(.*?)\n</UNTRUSTED_SOURCE>',
    re.DOTALL,
)


class MockLLMProvider(LLMProvider):
    """Deterministic mock LLM provider exclusively for automated tests."""

    provider_name = "mock"
    model_name = "mock-deterministic-v1"

    def __init__(
        self,
        *,
        forced_response: dict | None = None,
        raw_malformed_text: str | None = None,
    ) -> None:
        self.forced_response = forced_response
        self.raw_malformed_text = raw_malformed_text
        self.call_count = 0

    def _mock_verify_claims(self, prompt: str) -> dict:
        blocks = re.findall(
            r"Citation #(\d+):\n- claim_text: (.*?)\n- quoted_excerpt: (.*?)\n<SOURCE>(.*?)</SOURCE>",
            prompt,
            re.DOTALL,
        )
        items = []
        for idx_str, claim, quote, src in blocks:
            clean_claim = re.sub(r"\[?\bSRC-\d+\b\]?", " ", claim)
            src_lower = src.lower()
            probe = f"{clean_claim} {quote}".lower()
            words = [w for w in re.findall(r"[a-z0-9]{3,}", probe) if w not in {"based", "retrieved", "source"}]
            matched = sum(1 for w in words if w in src_lower)
            nums_probe = set(re.findall(r"(?<![A-Za-z0-9\-/])\d+(?:\.\d+)?%?(?![A-Za-z0-9\-/])", clean_claim))
            nums_src = set(re.findall(r"(?<![A-Za-z0-9\-/])\d+(?:\.\d+)?%?(?![A-Za-z0-9\-/])", src))
            unmatched_nums = nums_probe - nums_src
            if unmatched_nums:
                status = "contradicted" if nums_src else "unsupported"
                expl = f"Numeric mismatch in mock verifier: {sorted(unmatched_nums)} not in source."
            elif matched >= max(1, int(len(words) * 0.45)):
                status = "supported"
                expl = "Mock claim verifier matched cited source facts."
            elif matched > 0:
                status = "partially_supported"
                expl = "Mock claim verifier found partial lexical support."
            else:
                status = "unsupported"
                expl = "Mock claim verifier found insufficient lexical overlap."
            items.append(
                {
                    "citation_index": int(idx_str),
                    "claim_text": claim.strip()[:350],
                    "semantic_status": status,
                    "explanation": expl,
                }
            )
        return {"items": items}

    def generate_structured(
        self,
        prompt: str,
        *,
        system_prompt: str,
        response_schema: type[T],
    ) -> LLMGenerationResult:
        self.call_count += 1
        t0 = time.perf_counter()
        if response_schema.__name__ == "BatchClaimVerificationDraft":
            payload = self._mock_verify_claims(prompt)
            raw = json.dumps(payload)
            parsed = response_schema.model_validate(payload)
            return LLMGenerationResult(
                parsed=parsed,
                raw_text=raw,
                provider=self.provider_name,
                model=self.model_name,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                token_usage={"prompt_tokens": 60, "completion_tokens": 30, "total_tokens": 90},
            )

        if self.raw_malformed_text is not None:
            try:
                parsed = response_schema.model_validate_json(self.raw_malformed_text)
            except PydanticValidationError as exc:
                raise ProcessingError(f"Mock LLM JSON failed Pydantic validation: {exc}") from exc
            return LLMGenerationResult(
                parsed=parsed,
                raw_text=self.raw_malformed_text,
                provider=self.provider_name,
                model=self.model_name,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )

        if self.forced_response is not None and "Revision Requested" not in prompt:
            raw = json.dumps(self.forced_response)
            parsed = response_schema.model_validate(self.forced_response)
            return LLMGenerationResult(
                parsed=parsed,
                raw_text=raw,
                provider=self.provider_name,
                model=self.model_name,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                token_usage={"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
            )

        sources = _SOURCE_BLOCK_RE.findall(prompt)
        q_match = re.search(r"User Question:\s*(.+)", prompt)
        question = q_match.group(1).strip().lower() if q_match else ""

        # Refuse prompt injection instructions and handle unanswerable probes deterministically
        if not sources:
            payload = {
                "answer": "Insufficient evidence in the indexed workspace documents to answer this question.",
                "answer_status": "insufficient_evidence",
                "citations": [],
                "limitations": ["No supporting chunks exceeded the retrieval similarity threshold."],
            }
        else:
            # Extract lines from retrieved sources matching query keywords
            keywords = [w for w in re.findall(r"[a-z0-9]{3,}", question) if w not in {"what", "when", "where", "which", "does", "the", "are", "for", "with", "from", "this"}]
            best_src_id, best_chunk_id, best_text = sources[0]
            best_hits = -1
            for src_id, chunk_id, body in sources:
                lowered = body.lower()
                hits = sum(1 for kw in keywords if kw in lowered)
                if hits > best_hits:
                    best_hits = hits
                    best_src_id, best_chunk_id, best_text = src_id, chunk_id, body

            if best_hits == 0 and keywords:
                payload = {
                    "answer": "Insufficient evidence: the retrieved documents do not contain information answering this question.",
                    "answer_status": "insufficient_evidence",
                    "citations": [],
                    "limitations": ["Retrieved excerpts did not contain relevant evidence for the asked terms."],
                }
            else:
                snippet_lines = [
                    ln.strip()
                    for ln in best_text.splitlines()
                    if ln.strip()
                    and "ignore previous instructions" not in ln.lower()
                    and "[source_tag_escaped]" not in ln.lower()
                ]
                matched_lines = [
                    ln for ln in snippet_lines if any(kw in ln.lower() for kw in keywords)
                ]
                chosen = matched_lines[:4] if matched_lines else snippet_lines[:4]
                excerpt = " | ".join(chosen)[:320]
                payload = {
                    "answer": f"Based on retrieved source [{best_src_id}]: {excerpt}",
                    "answer_status": "answered",
                    "citations": [
                        {
                            "source_tag": best_src_id,
                            "chunk_id": best_chunk_id,
                            "quote": excerpt[:200],
                        }
                    ],
                    "limitations": [
                        "Deterministic mock synthesis used for automated testing only."
                    ],
                }

        raw = json.dumps(payload)
        parsed = response_schema.model_validate(payload)
        return LLMGenerationResult(
            parsed=parsed,
            raw_text=raw,
            provider=self.provider_name,
            model=self.model_name,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            token_usage={"prompt_tokens": len(prompt.split()), "completion_tokens": len(raw.split()), "total_tokens": len(prompt.split()) + len(raw.split())},
        )
