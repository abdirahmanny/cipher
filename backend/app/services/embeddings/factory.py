from threading import Lock

from app.core.config import Settings
from app.services.embeddings.base import EmbeddingProvider
from app.services.embeddings.bge_provider import BGEEmbeddingProvider

_CACHE_LOCK = Lock()
_PROVIDER_CACHE: dict[tuple[str, str, int], EmbeddingProvider] = {}


def get_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Return singleton cached embedding provider to avoid reloading weights."""
    key = (settings.HF_EMBEDDING_MODEL, settings.HF_DEVICE, settings.EMBEDDING_BATCH_SIZE)
    with _CACHE_LOCK:
        if key not in _PROVIDER_CACHE:
            _PROVIDER_CACHE[key] = BGEEmbeddingProvider(
                model_name=settings.HF_EMBEDDING_MODEL,
                model_version=settings.HF_EMBEDDING_VERSION,
                dimension=settings.HF_EMBEDDING_DIM,
                device=settings.HF_DEVICE,
                batch_size=settings.EMBEDDING_BATCH_SIZE,
                cpu_threads=settings.CPU_TORCH_THREADS,
            )
        return _PROVIDER_CACHE[key]
