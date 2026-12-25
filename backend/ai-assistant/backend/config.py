from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BASE_DIR / ".env", Path(__file__).resolve().parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: Literal["groq", "gemini", "ollama", "huggingface", "mock"] = "mock"

    groq_api_key: str = ""
    groq_model: str = "qwen/qwen3.8-27b"
    groq_fallback_model: str = "openai/gpt-oss-120b"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_fallback_model: str = "gemini-3.5-flash-lite"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"

    hf_api_key: str = ""
    hf_model: str = "Qwen/Qwen2.5-72B-Instruct"

    llm_temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    llm_max_tokens: int = Field(default=700, ge=64, le=4096)
    llm_timeout_seconds: float = Field(default=45.0, ge=5.0, le=300.0)
    llm_proxy_url: str = ""

    rag_mode: Literal["auto", "rag-java", "local"] = "auto"
    rag_service_url: str = "http://127.0.0.1:8081"
    rag_timeout_seconds: float = Field(default=15.0, ge=1.0, le=120.0)
    rag_docs_path: str = "../../site/docs"

    min_relevance_score: float = Field(default=0.25, ge=0.0, le=1.0)
    site_base_url: str = "http://localhost:5173/space-knowledge-base"
    cors_origins: str = "*"

    def active_model_name(self) -> str:
        models = {
            "groq": self.groq_model,
            "gemini": self.gemini_model,
            "ollama": self.ollama_model,
            "huggingface": self.hf_model,
            "mock": "mock-local",
        }
        return models[self.llm_provider]

    def parsed_cors_origins(self) -> list[str]:
        raw = self.cors_origins.strip()
        if not raw or raw == "*":
            return ["*"]
        return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]

    def resolved_docs_dir(self) -> Path:
        raw = Path(self.rag_docs_path)
        if raw.is_absolute():
            return raw.resolve()
        return (BASE_DIR / raw).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
