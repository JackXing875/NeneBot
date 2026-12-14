"""Application settings, loaded from environment variables and `.env` files.

`LLM_PROVIDER` selects the chat backend:

    ollama    local Ollama (default)
    claude    Anthropic API (ANTHROPIC_API_KEY)
    deepseek  DeepSeek API (OPENAI_COMPAT_API_KEY)
    openai    any OpenAI-compatible endpoint (OPENAI_COMPAT_*)
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

LLMProvider = Literal["ollama", "claude", "deepseek", "openai"]


def resolve_env_files() -> tuple[str, ...]:
    """Return layered env files: `.env`, then `.env.<APP_ENV>` (default `dev`)."""
    app_env = os.getenv("APP_ENV", "dev").strip().lower() or "dev"
    return (".env", f".env.{app_env}")


class Settings(BaseSettings):
    """Runtime configuration. Unknown keys in `.env` are ignored."""

    model_config = SettingsConfigDict(
        env_file=resolve_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "dev"

    # --- Server ---
    api_title: str = "NeneBot API"
    api_version: str = "0.7.0b1"
    host: str = "0.0.0.0"
    port: int = 8000
    cors_allow_origins: str = "*"  # comma-separated origins, or "*"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # --- Embedding model ---
    embedding_model_name: str = "BAAI/bge-small-zh-v1.5"
    vector_dim: int = 512

    # --- LLM provider ---
    llm_provider: LLMProvider = "ollama"
    llm_timeout_seconds: float = 120.0  # max wait for the next streamed chunk
    llm_max_retries: int = 2  # SDK-level retries for the cloud providers

    ollama_base_url: str = "http://127.0.0.1:11434"
    llm_model_name: str = "qwen2.5"
    llm_temperature_ollama: float = 0.7
    llm_top_p_ollama: float = 0.9

    anthropic_api_key: Optional[str] = None
    claude_model_name: str = "claude-haiku-4-5-20251001"
    llm_max_tokens_claude: int = 512

    openai_compat_api_key: Optional[str] = None
    openai_compat_base_url: str = "https://api.deepseek.com"
    openai_compat_model: str = "deepseek-chat"
    llm_temperature_openai: float = 0.7
    llm_max_tokens_openai: int = 512

    # --- Storage paths ---
    data_path: str = str(PROJECT_ROOT / "data" / "raw" / "train.jsonl")
    vector_index_path: str = str(PROJECT_ROOT / "vector_store" / "faiss_index.bin")
    knowledge_meta_path: str = str(PROJECT_ROOT / "vector_store" / "knowledge_base.json")
    frontend_dist_dir: str = str(PROJECT_ROOT / "frontend" / "dist")

    # --- Retrieval ---
    match_threshold: float = 0.55  # cosine similarity for a "close" sample (0-1)

    # --- Sessions ---
    session_backend: str = "memory"  # memory | redis
    redis_url: str = "redis://127.0.0.1:6379/0"
    session_ttl_seconds: int = 86400
    session_max_history: int = 20  # messages (user + assistant) kept per session

    # --- Access control ---
    api_auth_tokens: str = ""  # comma-separated bearer tokens; empty = /v1 is open
    api_rate_limit_count: int = 20
    api_rate_limit_window_seconds: int = 60

    # --- Telegram ---
    telegram_bot_token: Optional[str] = None
    telegram_mode: str = "polling"  # polling | webhook
    telegram_poll_timeout: int = 30
    telegram_top_k: int = 3
    telegram_webhook_path: str = "/integrations/telegram/webhook"
    telegram_webhook_secret: Optional[str] = None
    telegram_public_base_url: Optional[str] = None

    @field_validator("llm_provider", mode="before")
    @classmethod
    def _normalize_llm_provider(cls, value: object) -> str:
        """Accept `DeepSeek`, ` CLAUDE ` and similar spellings."""
        return str(value).strip().lower()

    @property
    def effective_llm_model(self) -> str:
        """Model name used by the active provider."""
        if self.llm_provider == "claude":
            return self.claude_model_name
        if self.llm_provider in ("deepseek", "openai"):
            return self.openai_compat_model
        return self.llm_model_name

    @property
    def cors_origins(self) -> list[str]:
        raw = self.cors_allow_origins.strip()
        if raw == "*":
            return ["*"]
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    @property
    def auth_tokens(self) -> list[str]:
        return [token.strip() for token in self.api_auth_tokens.split(",") if token.strip()]


settings = Settings()
