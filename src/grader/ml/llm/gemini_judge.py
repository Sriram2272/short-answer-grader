"""Google Gemini as the LLM judge (google-genai SDK, JSON response schema)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ValidationError

from ...core.errors import LLMUnavailable
from .base import JudgeRequest, JudgeResult, JudgeVerdict, ReferenceDraft, normalise_verdict
from .prompts import DRAFT_SYSTEM, JUDGE_SYSTEM, draft_user_prompt, judge_user_prompt

DEFAULT_MODEL = "gemini-2.5-flash"


class GeminiJudge:
    provider = "gemini"

    def __init__(
        self, api_key: str | None = None, model: str | None = None, client: Any = None
    ) -> None:
        self.model = model or DEFAULT_MODEL
        if client is None:
            from google import genai

            client = genai.Client(api_key=api_key)
        self._client = client

    async def _generate(self, system: str, user: str, schema: type[BaseModel]) -> Any:
        try:
            resp = await self._client.aio.models.generate_content(
                model=self.model,
                contents=user,
                config={
                    "system_instruction": system,
                    "response_mime_type": "application/json",
                    "response_schema": schema,
                },
            )
        # google-genai raises google.genai.errors.APIError plus transport errors
        except Exception as e:
            raise LLMUnavailable(f"gemini request failed: {type(e).__name__}") from e
        try:
            return schema.model_validate_json(resp.text or "")
        except ValidationError as e:
            raise LLMUnavailable("gemini returned output that does not match the schema") from e

    async def judge(self, request: JudgeRequest) -> JudgeResult:
        verdict = await self._generate(JUDGE_SYSTEM, judge_user_prompt(request), JudgeVerdict)
        return normalise_verdict(verdict, request, self.provider, self.model)

    async def draft_reference(
        self, question: str, context: Sequence[str], total_marks: float
    ) -> ReferenceDraft:
        draft: ReferenceDraft = await self._generate(
            DRAFT_SYSTEM, draft_user_prompt(question, context, total_marks), ReferenceDraft
        )
        return draft
