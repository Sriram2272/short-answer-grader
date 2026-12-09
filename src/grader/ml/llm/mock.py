"""A deterministic offline judge: for tests, demos without an API key, and local development.

It grades each rubric point by keyword overlap. It is not a language model and never appears in
evaluation results.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..guard import detect_injection
from ..text import concepts
from .base import JudgeRequest, JudgeResult, ReferenceDraft, RubricDraftPoint


class MockJudge:
    provider = "mock"
    model = "keyword-mock"

    def __init__(self) -> None:
        self.calls = 0

    async def judge(self, request: JudgeRequest) -> JudgeResult:
        self.calls += 1
        have = concepts(request.answer)
        per_point: dict[str, tuple[float, str]] = {}
        for p in request.points:
            want = concepts(" ".join(p.keywords)) if p.keywords else concepts(p.text)
            share = len(want & have) / len(want) if want else 0.0
            per_point[p.id] = (round(p.marks * share * 4) / 4, f"{share:.0%} of key terms present")
        awarded = sum(a for a, _ in per_point.values())
        return JudgeResult(
            awarded=awarded,
            max_marks=request.max_marks,
            per_point=per_point,
            feedback="Mock feedback: compare your answer with each rubric point.",
            confidence=0.8,
            injection_suspected=detect_injection(request.answer).flagged,
            provider=self.provider,
            model=self.model,
        )

    async def draft_reference(
        self, question: str, context: Sequence[str], total_marks: float
    ) -> ReferenceDraft:
        first = context[0].split(". ")[0].strip() if context else f"An answer to: {question}"
        return ReferenceDraft(
            model_answer=first,
            rubric=[
                RubricDraftPoint(
                    text=first, marks=total_marks, keywords=sorted(concepts(first))[:5]
                )
            ],
            cited_chunks=[0] if context else [],
        )
