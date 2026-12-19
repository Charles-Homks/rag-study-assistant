"""Runtime configuration, read from environment variables and an optional .env file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["gemini", "groq", "openrouter", "ollama", "openai", "anthropic", "none"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    data_dir: Path = Path("data")

    # Language model
    llm_provider: ProviderName = "gemini"
    llm_model: str | None = None  # None means the provider's default
    llm_api_key: str | None = None
    llm_base_url: str | None = None  # override, e.g. a remote Ollama host
    llm_temperature: float = 0.2

    # Embeddings and reranking (local ONNX models via fastembed)
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    reranker_model: str | None = "Xenova/ms-marco-MiniLM-L-6-v2"
    embedding_backend: Literal["fastembed", "hashing"] = "fastembed"

    # Chunking and retrieval
    chunk_words: int = 320
    chunk_overlap_words: int = 60
    retrieve_candidates: int = 30
    rerank_candidates: int = 12  # cross-encoder cost grows linearly with this
    context_chunks: int = 6

    # Uploads
    max_upload_mb: int = 50
    cors_origins: list[str] = ["http://localhost:5173"]

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "index"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "studyassist.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
