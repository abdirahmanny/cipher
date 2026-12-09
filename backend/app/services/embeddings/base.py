from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class EmbeddingBatchResult:
    vectors: list[list[float]]
    model_name: str
    model_version: str
    dimension: int
    latency_ms: float
    warnings: list[str] = field(default_factory=list)


@dataclass
class EmbeddingQueryResult:
    vector: list[float]
    model_name: str
    model_version: str
    dimension: int
    latency_ms: float
    warnings: list[str] = field(default_factory=list)


class EmbeddingProvider(ABC):
    """Abstract interface allowing embedding models to be swapped cleanly."""

    model_name: str
    model_version: str
    dimension: int
    max_tokens: int

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> EmbeddingBatchResult:
        """Generate normalized document passage embeddings."""

    @abstractmethod
    def embed_query(self, query: str) -> EmbeddingQueryResult:
        """Generate a normalized query embedding following model query conventions."""
