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

    # --- Server ---
    api_title: str = "NeneBot API"
    host: str = "0.0.0.0"
    port: int = 8000
    cors_allow_origins: str = "*"  # comma-separated origins, or "*"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # --- Character ---
    character: str = "nene"  # the pack to use: a directory in CHARACTERS_DIR
    characters_dir: str = str(PROJECT_ROOT / "characters")

    # --- LLM provider ---
    llm_provider: LLMProvider = "ollama"
    llm_timeout_seconds: float = 300.0  # max wait for the next streamed chunk
    llm_max_retries: int = 2  # SDK-level retries for the cloud providers
    llm_max_tokens: int = 2048  # upper limit for one reply, the model's thinking included
    llm_context_tokens: Optional[int] = None  # default: see `context_tokens`

    ollama_base_url: str = "http://127.0.0.1:11434"
    llm_model_name: str = "qwen2.5"
    llm_temperature_ollama: float = 0.7
    llm_top_p_ollama: float = 0.9

    anthropic_api_key: Optional[str] = None
    claude_model_name: str = "claude-haiku-5-5"

    openai_compat_api_key: Optional[str] = None
    openai_compat_base_url: str = "https://api.deepseek.com"
    openai_compat_model: str = "deepseek-flash"
    llm_temperature_openai: Optional[float] = None  # default: the server's

    # --- Retrieval ---
    embedding_model_name: Optional[str] = None  # default: by the character's language
    match_threshold: float = 0.55  # cosine similarity for a "close" sample (0-1)
    vector_store_dir: str = str(PROJECT_ROOT / "vector_store")  # one index per character

    # --- Web UI ---
    frontend_dist_dir: str = str(PROJECT_ROOT / "frontend" / "dist")

    # --- Sessions ---
    session_backend: str = "memory"  # memory | redis
    redis_url: str = "redis://127.0.0.1:6379/0"
    session_ttl_seconds: int = 86400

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
    def context_tokens(self) -> int:
        """How many tokens prompt and reply may have together."""
        if self.llm_context_tokens:
            return self.llm_context_tokens
        if self.llm_provider == "ollama":
            return 8192  # it is told to use this much, and takes memory for it
        if self.llm_provider == "claude" or "api.deepseek.com" in self.openai_compat_base_url:
            return 16384  # they allow far more
        return 4096  # servers for local models often start with this and refuse longer prompts

    @property
    def reply_tokens(self) -> int:
        """How many of them a prompt leaves free for the reply."""
        return min(self.llm_max_tokens, self.context_tokens // 4)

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
