"""Claude as the LLM judge, through the official Anthropic SDK with structured (Pydantic) output."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from ...core.errors import LLMUnavailable
from .base import JudgeRequest, JudgeResult, JudgeVerdict, ReferenceDraft, normalise_verdict
from .prompts import DRAFT_SYSTEM, JUDGE_SYSTEM, draft_user_prompt, judge_user_prompt

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicJudge:
    provider = "anthropic"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 60.0,
        effort: str = "medium",
        client: Any = None,
    ) -> None:
        self.model = model or DEFAULT_MODEL
        self.effort = effort
        if client is None:
            import anthropic

            client = anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout, max_retries=2)
        self._client = client

    async def _parse(self, system: str, user: str, schema: type[Any]) -> Any:
        import anthropic

        try:
            # Server-side fallback: if a safety classifier declines, the API re-runs the request on
            # a fallback model inside the same call instead of returning a refusal.
            response = await self._client.beta.messages.parse(
                model=self.model,
                max_tokens=16000,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_format=schema,
                output_config={"effort": self.effort},
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except anthropic.AuthenticationError as e:
            raise LLMUnavailable("Anthropic API key rejected") from e
        except anthropic.RateLimitError as e:
            raise LLMUnavailable("Anthropic rate limit reached") from e
        except anthropic.APIStatusError as e:
            raise LLMUnavailable(f"Anthropic API error {e.status_code}") from e
        except anthropic.APIConnectionError as e:
            raise LLMUnavailable("could not reach the Anthropic API") from e
        if response.stop_reason == "refusal":
            raise LLMUnavailable("the model declined to grade this answer")
        if response.parsed_output is None:
            raise LLMUnavailable(f"no structured output (stop_reason={response.stop_reason})")
        log.info(
            "llm call",
            extra={
                "provider": self.provider,
                "model": response.model,
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "request_id": getattr(response, "_request_id", None),
            },
        )
        return response.parsed_output

    async def judge(self, request: JudgeRequest) -> JudgeResult:
        verdict = await self._parse(JUDGE_SYSTEM, judge_user_prompt(request), JudgeVerdict)
        return normalise_verdict(verdict, request, self.provider, self.model)

    async def draft_reference(
        self, question: str, context: Sequence[str], total_marks: float
    ) -> ReferenceDraft:
        draft: ReferenceDraft = await self._parse(
            DRAFT_SYSTEM, draft_user_prompt(question, context, total_marks), ReferenceDraft
        )
        return draft
