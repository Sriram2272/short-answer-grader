"""Questions and their rubrics."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import NotFoundError, PermissionDenied, ValidationFailed
from ..db.models import Paper, Question, Role, User
from ..repositories import QuestionRepository, SubjectRepository
from ..schemas import QuestionCreate, QuestionUpdate, RubricPointIn


def _points(rubric: list[RubricPointIn]) -> list[dict[str, object]]:
    return [{"text": p.text, "marks": p.marks, "keywords": list(p.keywords)} for p in rubric]


class QuestionService:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session
        self.repo = QuestionRepository(session)

    async def check_subject(self, subject_id: int | None) -> None:
        if subject_id is not None and await SubjectRepository(self.s).get(subject_id) is None:
            raise ValidationFailed("subject not found")

    async def create(self, owner: User, data: QuestionCreate) -> Question:
        await self.check_subject(data.subject_id)
        q = Question(
            owner_id=owner.id,
            subject_id=data.subject_id,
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
        await self.s.refresh(q, ["rubric", "subject"])
        return q

    async def get(self, user: User, question_id: int) -> Question:
        q = await self.repo.get(question_id)
        if q is None or (user.role == Role.student and not await self.visible_to_students(q)):
            raise NotFoundError("question not found")
        return q

    async def visible_to_students(self, q: Question) -> bool:
        if q.paper_id is None:
            return q.is_published
        paper = await self.s.get(Paper, q.paper_id)
        return paper is not None and paper.is_published

    async def get_owned(self, user: User, question_id: int) -> Question:
        q = await self.get(user, question_id)
        if user.role != Role.admin and q.owner_id != user.id:
            raise PermissionDenied("not your question")
        return q

    async def update(self, user: User, question_id: int, data: QuestionUpdate) -> Question:
        q = await self.get_owned(user, question_id)
        await self.check_subject(data.subject_id)
        fields = data.model_dump(exclude_unset=True, exclude={"rubric"})
        for k, v in fields.items():
            setattr(q, k, v)
        if data.rubric is not None:
            await self.repo.replace_rubric(q, _points(data.rubric))
        if q.rubric and abs(sum(p.marks for p in q.rubric) - q.max_marks) > 1e-6:
            await self.s.rollback()
            raise ValidationFailed("rubric marks must add up to max_marks")
        await self.s.commit()
        await self.s.refresh(q, ["rubric", "subject"])
        return q

    async def delete(self, user: User, question_id: int) -> None:
        await self.repo.delete(await self.get_owned(user, question_id))
        await self.s.commit()

    async def find(
        self, user: User, limit: int, offset: int, mine: bool, subject_id: int | None = None
    ) -> Sequence[Question]:
        if user.role == Role.student:
            return await self.repo.find(None, True, limit, offset, subject_id)
        owner = user.id if (mine or user.role == Role.teacher) else None
        return await self.repo.find(owner, False, limit, offset, subject_id)
