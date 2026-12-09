import json
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.core.exceptions import (
    ProcessingError,
    ProviderConfigurationError,
    ProviderUnavailableError,
)
from app.services.llm.base import LLMGenerationResult, LLMProvider

T = TypeVar("T", bound=BaseModel)


class OllamaProvider(LLMProvider):
    """Optional local HTTP Ollama provider (never auto-downloads models)."""

    provider_name = "ollama"

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:11434",
        model_name: str = "llama3.2:3b",
        timeout_seconds: int = 30,
    ) -> None:
        if not base_url or not model_name:
            raise ProviderConfigurationError("OLLAMA_BASE_URL and OLLAMA_MODEL must be configured.")
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name.strip()
        self.timeout_seconds = timeout_seconds

    def generate_structured(
        self,
        prompt: str,
        *,
        system_prompt: str,
        response_schema: type[T],
    ) -> LLMGenerationResult:
        schema_json = json.dumps(response_schema.model_json_schema(), indent=2)
        payload = {
            "model": self.model_name,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        f"{system_prompt}\n\n"
                        f"Return ONLY valid JSON matching this schema:\n{schema_json}"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        }

        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=float(self.timeout_seconds)) as client:
                resp = client.post(f"{self.base_url}/api/chat", json=payload)
        except httpx.RequestError as exc:
            raise ProviderUnavailableError(
                f"Unable to reach Ollama at '{self.base_url}': {exc}. "
                "Ensure Ollama is running locally or configure GEMINI_API_KEY."
            ) from exc

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if resp.status_code == 404:
            raise ProviderConfigurationError(
                f"Ollama model '{self.model_name}' was not found at '{self.base_url}'. "
                f"Pull it manually with `ollama pull {self.model_name}`."
            )
        if resp.status_code >= 400:
            raise ProviderUnavailableError(
                f"Ollama returned HTTP {resp.status_code}: {resp.text[:300]}"
            )

        data = resp.json()
        raw_text = ((data.get("message") or {}).get("content") or "").strip()
        if not raw_text:
            raise ProcessingError("Ollama returned an empty message content.")

        try:
            parsed = response_schema.model_validate_json(raw_text)
        except PydanticValidationError as exc:
            raise ProcessingError(f"Ollama JSON failed Pydantic validation: {exc}") from exc

        token_usage = {
            "prompt_tokens": data.get("prompt_eval_count"),
            "completion_tokens": data.get("eval_count"),
            "total_tokens": (
                (data.get("prompt_eval_count") or 0) + (data.get("eval_count") or 0)
                if (data.get("prompt_eval_count") is not None or data.get("eval_count") is not None)
                else None
            ),
        }
        return LLMGenerationResult(
            parsed=parsed,
            raw_text=raw_text,
            provider=self.provider_name,
            model=self.model_name,
            latency_ms=latency_ms,
            token_usage=token_usage,
        )
