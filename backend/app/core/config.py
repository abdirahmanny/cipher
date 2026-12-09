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
    EMBEDDING_BATCH_SIZE: int = Field(default=16, ge=1, le=128)
    CHUNK_SIZE_TOKENS: int = Field(default=480, ge=64, le=512)
    CHUNK_OVERLAP_TOKENS: int = Field(default=64, ge=0, le=256)
    CHUNKING_VERSION: str = "llama_sentence_480_64_v1"

    # Retrieval & RAG Generation (Phase 2)
    RAG_TOP_K_DEFAULT: int = Field(default=5, ge=1, le=50)
    RAG_MIN_SIMILARITY_DEFAULT: float = Field(default=0.35, ge=0.0, le=1.0)
    RAG_MAX_CONTEXT_TOKENS: int = Field(default=2200, ge=256, le=16000)
    RAG_MAX_QUERY_CHARS: int = Field(default=1500, ge=10, le=10000)

    # LLM Provider (Zero-Cost Options: gemini | ollama | mock | "")
    LLM_PROVIDER: str = ""
    LLM_REQUEST_TIMEOUT_SECONDS: int = Field(default=30, ge=5, le=180)
    LLM_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.8-flash"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2:3b"

    # Default development workspace (not production authentication)
    DEFAULT_WORKSPACE_ID: str = "00000000-0000-0000-0000-000000000001"
    DEFAULT_WORKSPACE_NAME: str = "default"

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
