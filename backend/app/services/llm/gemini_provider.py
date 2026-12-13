import random
import time
from typing import TypeVar

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from app.core.exceptions import (
    ProcessingError,
    ProviderConfigurationError,
    ProviderUnavailableError,
)
from app.core.logging import get_logger
from app.core.metrics import get_telemetry
from app.services.llm.base import LLMGenerationResult, LLMProvider

logger = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)


def _is_permanent_auth_or_config_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in (
            "401",
            "403",
            "api_key_invalid",
            "api key not valid",
            "permission_denied",
            "unauthenticated",
        )
    )


def _is_retryable_error(exc: Exception) -> bool:
    if _is_permanent_auth_or_config_error(exc):
        return False
    msg = str(exc).lower()
    return any(tok in msg for tok in ("429", "rate limit", "resource_exhausted", "503", "504", "timeout", "temporarily"))


class GeminiProvider(LLMProvider):
    """Free-tier-compatible Google Gemini API adapter using the official google-genai SDK."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "gemini-3.8-flash",
        timeout_seconds: int = 30,
        max_retries: int = 2,
        retry_jitter_seconds: float = 0.5,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ProviderConfigurationError(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in environment or switch LLM_PROVIDER=ollama."
            )
        self.api_key = api_key.strip()
        self.model_name = model_name.strip()
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.retry_jitter_seconds = max(0.0, retry_jitter_seconds)

    def generate_structured(
        self,
        prompt: str,
        *,
        system_prompt: str,
        response_schema: type[T],
    ) -> LLMGenerationResult:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(timeout=self.timeout_seconds * 1000),
        )
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.1,
            response_mime_type="application/json",
            response_schema=response_schema,
        )

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            try:
                response = client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=config,
                )
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                raw_text = (response.text or "").strip()
                if not raw_text:
                    raise ProcessingError("Gemini returned an empty response body.")

                try:
                    parsed = response_schema.model_validate_json(raw_text)
                except PydanticValidationError as val_exc:
                    raise ProcessingError(
                        f"Gemini output failed Pydantic validation: {val_exc}"
                    ) from val_exc

                usage = getattr(response, "usage_metadata", None)
                token_usage = {}
                if usage is not None:
                    token_usage = {
                        "prompt_tokens": getattr(usage, "prompt_token_count", None),
                        "completion_tokens": getattr(usage, "candidates_token_count", None),
                        "total_tokens": getattr(usage, "total_token_count", None),
                    }

                return LLMGenerationResult(
                    parsed=parsed,
                    raw_text=raw_text,
                    provider=self.provider_name,
                    model=self.model_name,
                    latency_ms=latency_ms,
                    token_usage=token_usage,
                )
            except (ProcessingError, ProviderConfigurationError):
                raise
            except Exception as exc:
                last_exc = exc
                if _is_permanent_auth_or_config_error(exc):
                    get_telemetry().record_provider_failure(self.provider_name)
                    raise ProviderConfigurationError(
                        f"Gemini API authentication or permission error: {exc}"
                    ) from exc
                if attempt < self.max_retries and _is_retryable_error(exc):
                    jitter = random.uniform(0.0, self.retry_jitter_seconds)
                    backoff = min(30.0, 1.0 * (2**attempt) + jitter)
                    logger.warning(
                        "Retryable Gemini API error; backing off",
                        extra={"extra_fields": {"attempt": attempt + 1, "backoff_s": round(backoff, 3), "error": str(exc)}},
                    )
                    time.sleep(backoff)
                    continue
                get_telemetry().record_provider_failure(self.provider_name)
                raise ProviderUnavailableError(
                    f"Gemini API request failed: {exc}"
                ) from exc

        get_telemetry().record_provider_failure(self.provider_name)
        raise ProviderUnavailableError(f"Gemini API failed after retries: {last_exc}")
