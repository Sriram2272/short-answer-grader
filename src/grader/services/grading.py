"""Grading use cases: ad-hoc grading, student submissions, teacher review and overrides."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import Settings
from ..core.errors import NotFoundError, PermissionDenied, ValidationFailed
from ..db.models import Question, Role, Submission, User
from ..ml.hybrid import GradeInput, GradeResult
from ..ml.rubric import RubricPoint
from ..repositories import DocumentRepository, QuestionRepository, SubmissionRepository
from ..schemas import GradeOut, PointBreakdown
from .engine import Engine
from .materials import retrieve_for_owner
from .questions import QuestionService


def rubric_of(q: Question) -> list[RubricPoint] | None:
    return [
        RubricPoint(f"p{r.position + 1}", r.text, r.marks, tuple(r.keywords)) for r in q.rubric
    ] or None


def to_grade_out(res: GradeResult) -> GradeOut:
    llm_points = (
        res.llm.per_point if res.llm is not None and res.components.get("llm") is not None else {}
    )
    breakdown = [
        PointBreakdown(
            point_id=p.point_id,
            text=p.text,
            marks=p.marks,
            awarded=p.awarded,
            status=p.status,
            match=p.match,
            missing_keywords=p.missing_keywords,
            feedback=p.feedback,
            llm_awarded=llm_points[p.point_id][0] if p.point_id in llm_points else None,
            llm_justification=llm_points[p.point_id][1] if p.point_id in llm_points else None,
        )
        for p in res.rubric.points
    ]
    return GradeOut(
        score=res.score,
        max_marks=res.max_marks,
        confidence=res.confidence,
        needs_review=res.needs_review,
        review_reasons=res.review_reasons,
        components=res.components,
        breakdown=breakdown,
        feedback=res.feedback,
        injection_flagged=res.injection.flagged,
        fusion=res.fusion,
        llm_model=res.llm.model if res.llm is not None else None,
    )


class GradingService:
    def __init__(self, session: AsyncSession, engine: Engine, settings: Settings) -> None:
        self.s = session
        self.engine = engine
        self.settings = settings
        self.questions = QuestionRepository(session)
        self.submissions = SubmissionRepository(session)

    def _cache_key(self, inp: GradeInput) -> str:
        payload = json.dumps(
            [
                self.engine.version,
                inp.question,
                inp.reference_answer,
                inp.answer,
                inp.max_marks,
                [(p.text, p.marks, p.keywords) for p in inp.rubric or []],
                list(inp.context),
            ],
        )
        return "grade:" + hashlib.sha256(payload.encode()).hexdigest()

    async def grade(self, inp: GradeInput) -> GradeOut:
        if len(inp.answer) > self.settings.max_answer_chars:
            raise ValidationFailed(
                f"answer longer than {self.settings.max_answer_chars} characters"
            )
        key = self._cache_key(inp)
        if (hit := await self.engine.cache.get_json(key)) is not None:
            return GradeOut.model_validate(hit)
        out = to_grade_out(await self.engine.grader.grade(inp))
        await self.engine.cache.set_json(key, out.model_dump(), self.settings.cache_ttl_seconds)
        return out

    async def input_for(self, q: Question, answer: str) -> GradeInput:
        context: list[str] = []
        if q.use_course_material:
            hits = await retrieve_for_owner(
                DocumentRepository(self.s), self.engine, q.owner_id, q.prompt, k=3
            )
            context = [h.chunk.text for h in hits]
        return GradeInput(q.prompt, q.reference_answer, answer, q.max_marks, rubric_of(q), context)

    async def grade_and_store(
        self,
        q: Question,
        answer: str,
        *,
        student_id: int | None = None,
        student_ref: str | None = None,
        batch_job_id: int | None = None,
    ) -> Submission:
        out = await self.grade(await self.input_for(q, answer))
        return await self.store(
            q,
            answer,
            out,
            student_id=student_id,
            student_ref=student_ref,
            batch_job_id=batch_job_id,
        )

    async def store(
        self,
        q: Question,
        answer: str,
        out: GradeOut,
        *,
        student_id: int | None = None,
        student_ref: str | None = None,
        batch_job_id: int | None = None,
    ) -> Submission:
        sub = Submission(
            question_id=q.id,
            student_id=student_id,
            student_ref=student_ref,
            batch_job_id=batch_job_id,
            answer=answer,
            auto_score=out.score,
            max_marks=out.max_marks,
            confidence=out.confidence,
            needs_review=out.needs_review,
            review_reasons=out.review_reasons,
            components=out.components,
            breakdown=[b.model_dump() for b in out.breakdown],
            feedback=out.feedback,
            injection_flagged=out.injection_flagged,
            fusion=out.fusion,
            llm_model=out.llm_model,
            final_score=None if out.needs_review else out.score,
            graded_at=datetime.now(UTC),
        )
        return await self.submissions.add(sub)

    async def submit(self, question_id: int, student: User, answer: str) -> Submission:
        q = await self.questions.get(question_id)
        if q is None or (
            student.role == Role.student
            and not await QuestionService(self.s).visible_to_students(q)
        ):
            raise NotFoundError("question not found")
        sub = await self.grade_and_store(q, answer, student_id=student.id)
        await self.s.commit()
        return sub

    async def get_visible(self, submission_id: int, user: User) -> Submission:
        sub = await self.submissions.get(submission_id)
        if sub is None:
            raise NotFoundError("submission not found")
        if user.role == Role.student and sub.student_id != user.id:
            raise NotFoundError("submission not found")  # do not reveal that it exists
        if user.role == Role.teacher and sub.question.owner_id != user.id:
            raise PermissionDenied("not your question")
        return sub

    async def override(
        self, submission_id: int, reviewer: User, final_score: float, reason: str
    ) -> Submission:
        sub = await self.get_visible(submission_id, reviewer)
        if final_score > sub.max_marks:
            raise ValidationFailed(f"final score {final_score} exceeds max marks {sub.max_marks}")
        sub.final_score = final_score
        sub.override_reason = reason
        sub.overridden_by = reviewer.id
        sub.needs_review = False
        sub.reviewed_at = datetime.now(UTC)
        await self.s.commit()
        return sub

    async def accept(self, submission_id: int, reviewer: User) -> Submission:
        """Confirm the automatic score of a flagged submission."""
        sub = await self.get_visible(submission_id, reviewer)
        sub.final_score = sub.auto_score
        sub.needs_review = False
        sub.overridden_by = reviewer.id
        sub.reviewed_at = datetime.now(UTC)
        await self.s.commit()
        return sub

    async def list_for(self, user: User, **filters: Any) -> Sequence[Submission]:
        if user.role == Role.student:
            filters["student_id"] = user.id
        elif user.role == Role.teacher:
            filters["owner_id"] = user.id
        return await self.submissions.find(**filters)
