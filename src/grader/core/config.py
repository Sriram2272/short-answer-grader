"""Application settings, read from the environment (and a local .env file) by pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProvider = Literal["none", "anthropic", "openai", "azure_openai", "gemini", "mock"]
EmbedderKind = Literal["sbert", "onnx", "hashing"]


class GradingWeights(BaseSettings):
    """Weights for the fixed-weight fusion mode. They are normalised over the available components."""

    model_config = SettingsConfigDict(env_prefix="WEIGHT_", extra="ignore")

    classical: float = Field(0.35, ge=0)
    semantic: float = Field(0.20, ge=0)
    rubric: float = Field(0.25, ge=0)
    llm: float = Field(0.20, ge=0)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # Runtime
    environment: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"
    log_json: bool = True
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:5173"]

    # Storage
    database_url: str = "sqlite+aiosqlite:///./grader.db"
    redis_url: str | None = None
    cache_ttl_seconds: int = 7 * 24 * 3600

    # Auth
    jwt_secret: SecretStr = SecretStr("dev-only-change-me-dev-only-change-me")
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    rate_limit_default: str = "120/minute"
    rate_limit_grading: str = "30/minute"
    rate_limit_auth: str = "10/minute"

    # Uploads
    max_upload_bytes: int = 5 * 1024 * 1024
    max_batch_rows: int = 5_000
    max_answer_chars: int = 5_000

    # Grading engine
    model_dir: str = "artifacts"
    embedder: EmbedderKind = "sbert"
    sbert_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    fusion: Literal["learned", "weighted"] = "learned"
    weights: GradingWeights = Field(default_factory=GradingWeights)
    review_confidence_threshold: float = Field(0.6, ge=0, le=1)
    review_borderline_margin: float = Field(0.05, ge=0, le=0.5)  # fraction of max marks
    pass_mark_fraction: float = Field(0.5, ge=0, le=1)

    # LLM judge (provider-agnostic)
    llm_provider: LLMProvider = "none"
    llm_model: str | None = None
    llm_timeout_seconds: float = 60.0
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: SecretStr | None = None
    azure_openai_api_version: str = "2024-10-21"
    gemini_api_key: SecretStr | None = None

    # Bootstrap admin (created at startup when the users table is empty)
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: SecretStr | None = None

    # Cloudflare Turnstile on login and registration (off when unset)
    turnstile_secret_key: SecretStr | None = None
    # Built-in image captcha on login and registration
    captcha_enabled: bool = False

    @field_validator("database_url")
    @classmethod
    def _async_driver(cls, v: str) -> str:
        """Accept the plain ``postgres://`` URLs hosts hand out; the engine needs asyncpg."""
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+asyncpg://" + v[len(prefix) :]
        return v

    @model_validator(mode="after")
    def _no_default_secret_in_prod(self) -> Settings:
        if self.environment == "prod" and self.jwt_secret.get_secret_value().startswith("dev-only"):
            raise ValueError("JWT_SECRET must be set in production")
        if len(self.jwt_secret.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
