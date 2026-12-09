from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from pydantic import BaseModel

from app.core.config import Settings
from app.core.exceptions import (
    ProcessingError,
    ProviderConfigurationError,
    ProviderUnavailableError,
)
from app.services.llm.factory import get_llm_provider
from app.services.llm.gemini_provider import GeminiProvider
from app.services.llm.mock_provider import MockLLMProvider
from app.services.llm.ollama_provider import OllamaProvider


class _SampleOut(BaseModel):
    answer: str


def test_unconfigured_or_missing_gemini_key_raises_explicit_error(test_settings: Settings):
    cfg_empty = test_settings.model_copy(update={"LLM_PROVIDER": ""})
    with pytest.raises(ProviderConfigurationError):
        get_llm_provider(cfg_empty)

    cfg_gemini_nokey = test_settings.model_copy(
        update={"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": ""}
    )
    with pytest.raises(ProviderConfigurationError):
        get_llm_provider(cfg_gemini_nokey)


def test_gemini_provider_mocked_sdk_success_and_retry():
    provider = GeminiProvider(
        api_key="test-key-never-logged",
        model_name="gemini-3.8-flash",
        timeout_seconds=10,
        max_retries=1,
    )

    mock_resp = SimpleNamespace(
        text='{"answer": "Grounded response"}',
        usage_metadata=SimpleNamespace(
            prompt_token_count=42, candidates_token_count=12, total_token_count=54
        ),
    )
    mock_client = MagicMock()
    # Fail once with 429 rate limit, then succeed on bounded retry
    mock_client.models.generate_content.side_effect = [
        RuntimeError("429 RESOURCE_EXHAUSTED"),
        mock_resp,
    ]

    with patch("google.genai.Client", return_value=mock_client):
        res = provider.generate_structured("test", system_prompt="sys", response_schema=_SampleOut)

    assert res.provider == "gemini"
    assert res.model == "gemini-3.8-flash"
    assert res.parsed.answer == "Grounded response"
    assert res.token_usage["total_tokens"] == 54


def test_ollama_provider_mocked_http_and_unreachable_error():
    provider = OllamaProvider(base_url="http://localhost:11434", model_name="llama3.2:3b")

    mock_http_resp = MagicMock()
    mock_http_resp.status_code = 200
    mock_http_resp.json.return_value = {
        "message": {"content": '{"answer": "Local Ollama answer"}'},
        "prompt_eval_count": 30,
        "eval_count": 10,
    }

    with patch("httpx.Client.post", return_value=mock_http_resp):
        res = provider.generate_structured("prompt", system_prompt="sys", response_schema=_SampleOut)
    assert res.provider == "ollama"
    assert res.parsed.answer == "Local Ollama answer"
    assert res.token_usage["total_tokens"] == 40

    with patch("httpx.Client.post", side_effect=httpx.ConnectError("Connection refused")):
        with pytest.raises(ProviderUnavailableError):
            provider.generate_structured("prompt", system_prompt="sys", response_schema=_SampleOut)


def test_mock_provider_malformed_json_raises_processing_error():
    bad = MockLLMProvider(raw_malformed_text="{not-valid-json")
    with pytest.raises(ProcessingError):
        bad.generate_structured("prompt", system_prompt="sys", response_schema=_SampleOut)

    # Confirm explicit ProcessingError wrapping happens in Gemini/Ollama too
    provider = GeminiProvider(api_key="dummy", max_retries=0)
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        text="not-json", usage_metadata=None
    )
    with patch("google.genai.Client", return_value=mock_client):
        with pytest.raises(ProcessingError):
            provider.generate_structured("p", system_prompt="s", response_schema=_SampleOut)
