import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.core.config import Settings
from app.core.exceptions import ProviderUnavailableError
from app.core.logging import get_logger

logger = get_logger(__name__)

_RERANKER_LOCK = threading.Lock()
_RERANKER_MODEL_CACHE: dict[tuple[str, int], object] = {}


@dataclass
class RerankResult:
    """Cross-encoder scoring output; raw scores are uncalibrated relevance logits."""

    scores: list[float]
    latency_ms: float
    model_name: str
    model_version: str
    warnings: list[str] = field(default_factory=list)


class RerankerProvider(ABC):
    """Abstract cross-encoder reranking interface for query-passage pairs."""

    model_name: str
    model_version: str

    @abstractmethod
    def score_pairs(self, query: str, passages: list[str]) -> RerankResult:
        raise NotImplementedError


class BGECrossEncoderReranker(RerankerProvider):
    """Lazy CPU singleton adapter for local Sentence-Transformers CrossEncoder."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.model_name = settings.HF_RERANKER_MODEL
        self.model_version = settings.RERANKER_VERSION
        self.batch_size = settings.RERANKER_BATCH_SIZE
        self.max_length = settings.RERANKER_MAX_LENGTH

    def _get_model(self):
        cache_key = (self.model_name, self.max_length)
        if cache_key not in _RERANKER_MODEL_CACHE:
            with _RERANKER_LOCK:
                if cache_key not in _RERANKER_MODEL_CACHE:
                    try:
                        import torch
                        from sentence_transformers import CrossEncoder

                        torch.set_num_threads(max(1, self.settings.CPU_TORCH_THREADS))
                        t0 = time.perf_counter()
                        try:
                            model = CrossEncoder(
                                self.model_name,
                                max_length=self.max_length,
                                device="cpu",
                                local_files_only=True,
                            )
                        except Exception:
                            model = CrossEncoder(
                                self.model_name,
                                max_length=self.max_length,
                                device="cpu",
                            )
                        load_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                        _RERANKER_MODEL_CACHE[cache_key] = model
                        logger.info(
                            "Initialized local CPU cross-encoder reranker",
                            extra={
                                "extra_fields": {
                                    "model": self.model_name,
                                    "max_length": self.max_length,
                                    "load_ms": load_ms,
                                }
                            },
                        )
                    except Exception as exc:
                        raise ProviderUnavailableError(
                            f"Failed to load cross-encoder model '{self.model_name}': {exc}"
                        ) from exc
        return _RERANKER_MODEL_CACHE[cache_key]

    def score_pairs(self, query: str, passages: list[str]) -> RerankResult:
        if not passages:
            return RerankResult(
                scores=[],
                latency_ms=0.0,
                model_name=self.model_name,
                model_version=self.model_version,
            )
        if not self.settings.RERANKER_ENABLED:
            raise ProviderUnavailableError("Cross-encoder reranker is disabled via configuration.")

        model = self._get_model()
        pairs = [(query, p) for p in passages]
        t0 = time.perf_counter()
        try:
            raw_scores = model.predict(
                pairs,
                batch_size=self.batch_size,
                show_progress_bar=False,
            )
            scores = [round(float(s), 6) for s in raw_scores]
        except Exception as exc:
            raise ProviderUnavailableError(
                f"Cross-encoder inference failed for '{self.model_name}': {exc}"
            ) from exc
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return RerankResult(
            scores=scores,
            latency_ms=latency_ms,
            model_name=self.model_name,
            model_version=self.model_version,
        )


class MockRerankerProvider(RerankerProvider):
    """Deterministic lightweight reranker for automated tests."""

    def __init__(
        self,
        *,
        model_name: str = "mock-cross-encoder",
        model_version: str = "test-v1",
        raise_error: bool = False,
    ) -> None:
        self.model_name = model_name
        self.model_version = model_version
        self.raise_error = raise_error

    def score_pairs(self, query: str, passages: list[str]) -> RerankResult:
        if self.raise_error:
            raise ProviderUnavailableError("Simulated cross-encoder failure")
        q_terms = {t.lower() for t in query.split() if len(t) > 2}
        scores: list[float] = []
        for p in passages:
            p_lower = p.lower()
            hits = sum(1 for t in q_terms if t in p_lower)
            scores.append(round(float(hits) / max(1, len(q_terms)), 6))
        return RerankResult(
            scores=scores,
            latency_ms=1.0,
            model_name=self.model_name,
            model_version=self.model_version,
        )
