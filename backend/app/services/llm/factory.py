from app.core.config import Settings
from app.core.exceptions import ProviderConfigurationError
from app.services.llm.base import LLMProvider
from app.services.llm.gemini_provider import GeminiProvider
from app.services.llm.mock_provider import MockLLMProvider
from app.services.llm.ollama_provider import OllamaProvider


def get_llm_provider(settings: Settings) -> LLMProvider:
    """Resolve configured LLMProvider without ever silently substituting a mock."""
    provider = (settings.LLM_PROVIDER or "").strip().lower()
    if not provider:
        raise ProviderConfigurationError(
            "No LLM_PROVIDER is configured. Set LLM_PROVIDER=gemini with GEMINI_API_KEY, "
            "or LLM_PROVIDER=ollama with a running local Ollama instance. "
            "Semantic search (/api/v1/rag/search) remains available without an LLM."
        )

    if provider == "gemini":
        return GeminiProvider(
            api_key=settings.GEMINI_API_KEY,
            model_name=settings.GEMINI_MODEL,
            timeout_seconds=settings.LLM_REQUEST_TIMEOUT_SECONDS,
            max_retries=settings.LLM_MAX_RETRIES,
            retry_jitter_seconds=settings.LLM_RETRY_JITTER_SECONDS,
        )

    if provider == "ollama":
        return OllamaProvider(
            base_url=settings.OLLAMA_BASE_URL,
            model_name=settings.OLLAMA_MODEL,
            timeout_seconds=settings.LLM_REQUEST_TIMEOUT_SECONDS,
            retry_jitter_seconds=settings.LLM_RETRY_JITTER_SECONDS,
        )

    if provider == "mock":
        return MockLLMProvider()

    raise ProviderConfigurationError(
        f"Unsupported LLM_PROVIDER '{provider}'. Supported values: gemini, ollama."
    )
