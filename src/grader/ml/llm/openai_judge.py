"""OpenAI and Azure OpenAI as the LLM judge (JSON mode, validated with Pydantic)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ValidationError

from ...core.errors import LLMUnavailable
from .base import JudgeRequest, JudgeResult, JudgeVerdict, ReferenceDraft, normalise_verdict
from .prompts import DRAFT_SYSTEM, JUDGE_SYSTEM, draft_user_prompt, judge_user_prompt

DEFAULT_MODEL = "gpt-4o-mini"


def _schema_hint(schema: type[BaseModel]) -> str:
    return "Respond with a single JSON object matching this JSON Schema:\n" + json.dumps(
        schema.model_json_schema()
    )


class OpenAIJudge:
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 60.0,
        azure_endpoint: str | None = None,
        api_version: str | None = None,
        client: Any = None,
    ) -> None:
        self.provider = "azure_openai" if azure_endpoint else "openai"
        self.model = model or DEFAULT_MODEL  # on Azure this is the deployment name
        if client is None:
            import openai

            client = (
                openai.AsyncAzureOpenAI(
                    api_key=api_key,
                    azure_endpoint=azure_endpoint,
                    api_version=api_version,
                    timeout=timeout,
                )
                if azure_endpoint
                else openai.AsyncOpenAI(api_key=api_key, timeout=timeout)
            )
        self._client = client

    async def _complete(self, system: str, user: str, schema: type[BaseModel]) -> Any:
        try:
            resp = await self._client.chat.completions.create(
                model=self.model,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": f"{system}\n\n{_schema_hint(schema)}"},
                    {"role": "user", "content": user},
                ],
            )
        except Exception as e:  # the openai SDK's errors all derive from openai.OpenAIError
            raise LLMUnavailable(f"{self.provider} request failed: {type(e).__name__}") from e
        content = resp.choices[0].message.content or ""
        try:
            return schema.model_validate_json(content)
        except ValidationError as e:
            raise LLMUnavailable(
                f"{self.provider} returned output that does not match the schema"
            ) from e

    async def judge(self, request: JudgeRequest) -> JudgeResult:
        verdict = await self._complete(JUDGE_SYSTEM, judge_user_prompt(request), JudgeVerdict)
        return normalise_verdict(verdict, request, self.provider, self.model)

    async def draft_reference(
        self, question: str, context: Sequence[str], total_marks: float
    ) -> ReferenceDraft:
        draft: ReferenceDraft = await self._complete(
            DRAFT_SYSTEM, draft_user_prompt(question, context, total_marks), ReferenceDraft
        )
        return draft
