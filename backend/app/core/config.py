from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "cipher"
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"
    API_CORS_ORIGINS: str = "http://localhost:3000"

    # Database
    DATABASE_URL: str = (
        "postgresql+psycopg://cipher_user:cipher_local_dev@localhost:5432/cipher"
    )
    DB_ECHO: bool = False

    # Storage
    STORAGE_BACKEND: Literal["local"] = "local"
    LOCAL_STORAGE_DIR: str = "./local_storage"
    MAX_UPLOAD_SIZE_MB: int = 25

    # Worker
    WORKER_MAX_CONCURRENCY: int = Field(default=1, ge=1, le=4)
    JOB_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    AUTO_RECOVER_INTERRUPTED_JOBS: bool = True

    # Extraction & OCR
    OCR_PRIMARY_ENGINE: Literal["tesseract", "paddleocr", "easyocr"] = "tesseract"
    OCR_FALLBACK_ENGINE: str = ""
    OCR_PAGE_TEXT_MIN_CHARS: int = Field(default=50, ge=0)
    OCR_PAGE_MIN_WORDS: int = Field(default=8, ge=0)
    OCR_MAX_GARBLED_RATIO: float = Field(default=0.15, ge=0.0, le=1.0)
    OCR_IMAGE_COVERAGE_THRESHOLD: float = Field(default=0.35, ge=0.0, le=1.0)
    OCR_RENDER_DPI: int = Field(default=250, ge=100, le=400)
    OCR_PREPROCESS_DEFAULT: bool = True

    # Compliance demo policy defaults
    COMPLIANCE_DEMO_MAX_DOC_AGE_YEARS: int = Field(default=3, ge=1, le=20)

    # Sample & evaluation paths
    SAMPLE_DOCUMENTS_DIR: str = "../sample_documents"
    EVALUATION_REPORTS_DIR: str = "../evaluation/reports"
    EVALUATION_DATASETS_DIR: str = "../evaluation/datasets"

    # Chunking & Embeddings (Phase 2)
    HF_EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    HF_EMBEDDING_DIM: int = Field(default=384, ge=64, le=4096)
    HF_EMBEDDING_VERSION: str = "bge-small-en-v1.5-norm-v1"
    HF_DEVICE: str = "cpu"
    CPU_TORCH_THREADS: int = Field(default=4, ge=1, le=32)
    EMBEDDING_BATCH_SIZE: int = Field(default=16, ge=1, le=128)
    CHUNK_SIZE_TOKENS: int = Field(default=480, ge=64, le=512)
    CHUNK_OVERLAP_TOKENS: int = Field(default=64, ge=0, le=256)
    CHUNKING_VERSION: str = "llama_sentence_480_64_v1"

    # Retrieval & RAG Generation (Phase 2 & Phase 3)
    RAG_TOP_K_DEFAULT: int = Field(default=5, ge=1, le=50)
    RAG_MIN_SIMILARITY_DEFAULT: float = Field(default=0.35, ge=0.0, le=1.0)
    RAG_MAX_CONTEXT_TOKENS: int = Field(default=2200, ge=256, le=16000)
    RAG_MAX_QUERY_CHARS: int = Field(default=1500, ge=10, le=10000)

    # Phase 3 & 5 Advanced Retrieval, RRF, HNSW & Reranking
    RETRIEVAL_DEFAULT_STRATEGY: Literal[
        "keyword", "vector", "metadata_filtered", "hybrid_rrf", "hybrid_rerank", "adaptive"
    ] = "hybrid_rerank"
    RETRIEVAL_KEYWORD_CANDIDATES: int = Field(default=20, ge=1, le=100)
    RETRIEVAL_VECTOR_CANDIDATES: int = Field(default=20, ge=1, le=100)
    RETRIEVAL_RRF_K: int = Field(default=60, ge=1, le=500)
    FTS_TEXT_SEARCH_CONFIG: str = "english"
    VECTOR_SEARCH_USE_HNSW: bool = False
    VECTOR_HNSW_EF_SEARCH: int = Field(default=100, ge=10, le=1000)
    RERANKER_ENABLED: bool = True
    HF_RERANKER_MODEL: str = "BAAI/bge-reranker-base"
    RERANKER_VERSION: str = "bge-reranker-base-v1"
    RERANKER_CANDIDATE_COUNT: int = Field(default=15, ge=1, le=50)
    RERANKER_BATCH_SIZE: int = Field(default=4, ge=1, le=32)
    RERANKER_MAX_LENGTH: int = Field(default=512, ge=64, le=1024)
    RERANKER_ADAPTIVE_MARGIN_THRESHOLD: float = Field(default=0.0025, ge=0.0, le=0.05)
    RAG_DEDUP_SIMILARITY_THRESHOLD: float = Field(default=0.90, ge=0.5, le=1.0)
    RAG_ADJACENT_CHUNK_WINDOW: int = Field(default=1, ge=0, le=2)

    # Phase 5 Caching & Security Guardrails
    CACHE_ENABLED: bool = True
    MAX_PDF_PAGES: int = Field(default=200, ge=1, le=2000)
    JOB_RETRY_BACKOFF_SECONDS: float = Field(default=2.0, ge=0.0, le=120.0)
    LLM_RETRY_JITTER_SECONDS: float = Field(default=0.5, ge=0.0, le=5.0)

    # Phase 3 Semantic Citation Verification & External Budget
    SEMANTIC_VERIFICATION_MODE: Literal["hybrid", "deterministic", "disabled"] = "hybrid"
    RAG_MAX_CORRECTION_ATTEMPTS: int = Field(default=1, ge=0, le=2)
    EXTERNAL_EVAL_REQUEST_BUDGET: int = Field(default=40, ge=1, le=500)

    # LLM Provider (Zero-Cost Options: gemini | ollama | mock | "")
    LLM_PROVIDER: str = ""
    LLM_REQUEST_TIMEOUT_SECONDS: int = Field(default=30, ge=5, le=180)
    LLM_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2:3b"

    # Default development workspace & Phase 4 authentication / session controls
    DEFAULT_WORKSPACE_ID: str = "00000000-0000-0000-0000-000000000001"
    DEFAULT_WORKSPACE_NAME: str = "default"
    SESSION_COOKIE_NAME: str = "cipher_session"
    CSRF_COOKIE_NAME: str = "cipher_csrf"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"
    SESSION_TTL_HOURS: int = Field(default=24, ge=1, le=720)
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    LOGIN_RATE_LIMIT_MAX_ATTEMPTS: int = Field(default=10, ge=3, le=100)
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=300, ge=30, le=3600)
    DEMO_SEED_ENABLED: bool = True

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def storage_path(self) -> Path:
        return Path(self.LOCAL_STORAGE_DIR).resolve()

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.API_CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
