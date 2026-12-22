import time
from threading import Lock
from typing import Any

from llama_index.core.base.embeddings.base import BaseEmbedding
from pydantic import PrivateAttr

from app.core.exceptions import ProcessingError
from app.core.logging import get_logger
from app.services.embeddings.base import (
    EmbeddingBatchResult,
    EmbeddingProvider,
    EmbeddingQueryResult,
)

logger = get_logger(__name__)

# Official BGE v1.5 retrieval query prefix recommended by BAAI/bge-small-en-v1.5
BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class BGEEmbeddingProvider(EmbeddingProvider):
    """Local CPU SentenceTransformer provider for BAAI/bge-small-en-v1.5 (384-dim)."""

    def __init__(
        self,
        *,
        model_name: str = "BAAI/bge-small-en-v1.5",
        model_version: str = "bge-small-en-v1.5-norm-v1",
        dimension: int = 384,
        device: str = "cpu",
        batch_size: int = 16,
        cpu_threads: int = 4,
    ) -> None:
        self.model_name = model_name
        self.model_version = model_version
        self.dimension = dimension
        self.device = device
        self.batch_size = batch_size
        self.cpu_threads = max(1, cpu_threads)
        self.max_tokens = 512
        self._model: Any = None
        self._load_lock = Lock()

    def _get_model(self) -> Any:
        if self._model is None:
            with self._load_lock:
                if self._model is None:
                    import torch
                    from sentence_transformers import SentenceTransformer

                    if self.device == "cpu":
                        torch.set_num_threads(self.cpu_threads)
                    t0 = time.perf_counter()
                    try:
                        model = SentenceTransformer(
                            self.model_name, device=self.device, local_files_only=True
                        )
                    except Exception:
                        model = SentenceTransformer(self.model_name, device=self.device)
                    model.max_seq_length = self.max_tokens
                    self._model = model
                    load_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    logger.info(
                        "Loaded local embedding model",
                        extra={
                            "extra_fields": {
                                "model": self.model_name,
                                "device": self.device,
                                "load_ms": load_ms,
                            }
                        },
                    )
        return self._model

    def _check_token_lengths(self, texts: list[str], model: Any) -> list[str]:
        warnings: list[str] = []
        tokenizer = getattr(model, "tokenizer", None)
        if tokenizer is None:
            return warnings
        for idx, text in enumerate(texts):
            # Inspect token length cleanly without triggering HF max_length warning
            orig_max = getattr(tokenizer, "model_max_length", 512)
            try:
                tokenizer.model_max_length = 100000
                tok_len = len(tokenizer.encode(text, add_special_tokens=True))
            finally:
                tokenizer.model_max_length = orig_max
            if tok_len > self.max_tokens:
                warnings.append(
                    f"Input index {idx} has {tok_len} tokens (> {self.max_tokens}); truncated by model."
                )
        return warnings

    def embed_documents(self, texts: list[str]) -> EmbeddingBatchResult:
        if not texts:
            return EmbeddingBatchResult(
                vectors=[],
                model_name=self.model_name,
                model_version=self.model_version,
                dimension=self.dimension,
                latency_ms=0.0,
            )
        t0 = time.perf_counter()
        try:
            model = self._get_model()
            warnings = self._check_token_lengths(texts, model)
            arr = model.encode(
                texts,
                batch_size=self.batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
            vectors = [[float(x) for x in row] for row in arr]
            if vectors and len(vectors[0]) != self.dimension:
                raise ProcessingError(
                    f"Embedding dimension mismatch: expected {self.dimension}, got {len(vectors[0])}"
                )
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return EmbeddingBatchResult(
                vectors=vectors,
                model_name=self.model_name,
                model_version=self.model_version,
                dimension=self.dimension,
                latency_ms=latency_ms,
                warnings=warnings,
            )
        except ProcessingError:
            raise
        except Exception as exc:
            raise ProcessingError(f"Failed to generate document embeddings: {exc}") from exc

    def embed_query(self, query: str) -> EmbeddingQueryResult:
        t0 = time.perf_counter()
        try:
            model = self._get_model()
            prefixed = (
                f"{BGE_QUERY_INSTRUCTION}{query.strip()}"
                if "bge" in self.model_name.lower()
                else query.strip()
            )
            warnings = self._check_token_lengths([prefixed], model)
            arr = model.encode(
                [prefixed],
                batch_size=1,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
            vec = [float(x) for x in arr[0]]
            if len(vec) != self.dimension:
                raise ProcessingError(
                    f"Query embedding dimension mismatch: expected {self.dimension}, got {len(vec)}"
                )
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return EmbeddingQueryResult(
                vector=vec,
                model_name=self.model_name,
                model_version=self.model_version,
                dimension=self.dimension,
                latency_ms=latency_ms,
                warnings=warnings,
            )
        except ProcessingError:
            raise
        except Exception as exc:
            raise ProcessingError(f"Failed to generate query embedding: {exc}") from exc


class CipherLlamaIndexEmbedding(BaseEmbedding):
    """LlamaIndex BaseEmbedding adapter delegating to our singleton EmbeddingProvider."""

    _provider: EmbeddingProvider = PrivateAttr()

    def __init__(self, provider: EmbeddingProvider, **kwargs: Any) -> None:
        super().__init__(model_name=provider.model_name, **kwargs)
        self._provider = provider

    def _get_query_embedding(self, query: str) -> list[float]:
        return self._provider.embed_query(query).vector

    async def _aget_query_embedding(self, query: str) -> list[float]:
        return self._get_query_embedding(query)

    def _get_text_embedding(self, text: str) -> list[float]:
        return self._provider.embed_documents([text]).vectors[0]

    async def _aget_text_embedding(self, text: str) -> list[float]:
        return self._get_text_embedding(text)

    def _get_text_embeddings(self, texts: list[str]) -> list[list[float]]:
        return self._provider.embed_documents(texts).vectors
