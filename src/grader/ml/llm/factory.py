"""Build the configured LLM judge, or None when the LLM component is switched off."""

from __future__ import annotations

from ...core.config import Settings
from ...core.errors import ValidationFailed
from .base import LLMJudge


def _secret(value: object) -> str | None:
    getter = getattr(value, "get_secret_value", None)
    return str(getter()) if getter else None


def build_judge(settings: Settings) -> LLMJudge | None:
    provider = settings.llm_provider
    if provider == "none":
        return None
    if provider == "mock":
        from .mock import MockJudge

        return MockJudge()
    if provider == "anthropic":
        from .anthropic_judge import AnthropicJudge

        return AnthropicJudge(
            api_key=_secret(settings.anthropic_api_key),
            model=settings.llm_model,
            timeout=settings.llm_timeout_seconds,
        )
    if provider in ("openai", "azure_openai"):
        from .openai_judge import OpenAIJudge

        if provider == "azure_openai" and not settings.azure_openai_endpoint:
            raise ValidationFailed(
                "AZURE_OPENAI_ENDPOINT is required for llm_provider=azure_openai"
            )
        return OpenAIJudge(
            api_key=_secret(
                settings.azure_openai_api_key
                if provider == "azure_openai"
                else settings.openai_api_key
            ),
            model=settings.llm_model,
            timeout=settings.llm_timeout_seconds,
            azure_endpoint=settings.azure_openai_endpoint if provider == "azure_openai" else None,
            api_version=settings.azure_openai_api_version,
        )
    from .gemini_judge import GeminiJudge

    return GeminiJudge(api_key=_secret(settings.gemini_api_key), model=settings.llm_model)
