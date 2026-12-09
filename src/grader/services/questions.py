"""Questions and their rubrics."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import NotFoundError, PermissionDenied, ValidationFailed
from ..db.models import Question, Role, User
from ..repositories import QuestionRepository
from ..schemas import QuestionCreate, QuestionUpdate, RubricPointIn


def _points(rubric: list[RubricPointIn]) -> list[dict[str, object]]:
    return [{"text": p.text, "marks": p.marks, "keywords": list(p.keywords)} for p in rubric]


class QuestionService:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session
        self.repo = QuestionRepository(session)

    async def create(self, owner: User, data: QuestionCreate) -> Question:
        q = Question(
            owner_id=owner.id,
            title=data.title,
            prompt=data.prompt,
            reference_answer=data.reference_answer,
            max_marks=data.max_marks,
            use_course_material=data.use_course_material,
            is_published=data.is_published,
        )
        await self.repo.add(q)
        if data.rubric:
            await self.repo.replace_rubric(q, _points(data.rubric))
        await self.s.commit()
        await self.s.refresh(q, ["rubric"])
        return q

    async def get(self, user: User, question_id: int) -> Question:
        q = await self.repo.get(question_id)
        if q is None or (user.role == Role.student and not q.is_published):
            raise NotFoundError("question not found")
        return q

    async def get_owned(self, user: User, question_id: int) -> Question:
        q = await self.get(user, question_id)
        if user.role != Role.admin and q.owner_id != user.id:
            raise PermissionDenied("not your question")
        return q

    async def update(self, user: User, question_id: int, data: QuestionUpdate) -> Question:
        q = await self.get_owned(user, question_id)
        fields = data.model_dump(exclude_unset=True, exclude={"rubric"})
        for k, v in fields.items():
            setattr(q, k, v)
        if data.rubric is not None:
            await self.repo.replace_rubric(q, _points(data.rubric))
        if q.rubric and abs(sum(p.marks for p in q.rubric) - q.max_marks) > 1e-6:
            await self.s.rollback()
            raise ValidationFailed("rubric marks must add up to max_marks")
        await self.s.commit()
        await self.s.refresh(q, ["rubric"])
        return q

    async def delete(self, user: User, question_id: int) -> None:
        await self.repo.delete(await self.get_owned(user, question_id))
        await self.s.commit()

    async def find(self, user: User, limit: int, offset: int, mine: bool) -> Sequence[Question]:
        if user.role == Role.student:
            return await self.repo.find(None, True, limit, offset)
        owner = user.id if (mine or user.role == Role.teacher) else None
        return await self.repo.find(owner, False, limit, offset)
