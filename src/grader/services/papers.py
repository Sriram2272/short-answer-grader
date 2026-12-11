"""Subjects, question papers and per-student totals."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import ConflictError, NotFoundError, PermissionDenied, ValidationFailed
from ..db.models import Paper, Question, Role, Subject, Submission, User, utcnow
from ..repositories import PaperRepository, QuestionRepository, SubjectRepository
from ..schemas import (
    PaperResultItem,
    PaperResultOut,
    PaperResultsOut,
    PaperSubmit,
    PaperSummary,
    PaperUpdate,
    QuestionOut,
    QuestionStudentView,
    StudentResultRow,
    SubjectCreate,
    SubjectOut,
    SubjectRef,
)
from .grading import GradingService
from .paper_parser import ParsedPaper


def _score(sub: Submission) -> float:
    value = sub.final_score if sub.final_score is not None else sub.auto_score
    return float(value or 0.0)


def _percent(total: float, out_of: float) -> float:
    return round(100 * total / out_of, 1) if out_of else 0.0


class SubjectService:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session
        self.repo = SubjectRepository(session)

    async def find(self) -> list[SubjectOut]:
        questions = await self.repo.counts(Question)
        papers = await self.repo.counts(Paper)
        return [
            SubjectOut(
                id=s.id,
                code=s.code,
                name=s.name,
                questions=questions.get(s.id, 0),
                papers=papers.get(s.id, 0),
            )
            for s in await self.repo.find()
        ]

    async def create(self, data: SubjectCreate) -> Subject:
        if await self.repo.by_code(data.code):
            raise ConflictError("a subject with this code already exists")
        subject = await self.repo.add(Subject(code=data.code.upper(), name=data.name))
        await self.s.commit()
        return subject

    async def delete(self, subject_id: int) -> None:
        subject = await self.repo.get(subject_id)
        if subject is None:
            raise NotFoundError("subject not found")
        await self.repo.delete(subject)
        await self.s.commit()

    async def match_or_create(self, text: str) -> Subject | None:
        """``CSB306 - Natural Language Processing`` (or just the code) from a paper header."""
        if not text.strip():
            return None
        code, _, name = text.replace("–", "-").replace(":", "-").partition("-")
        code = code.strip()[:30]
        found = await self.repo.by_code(code)
        if found:
            return found
        return await self.repo.add(Subject(code=code.upper(), name=(name.strip() or code)[:200]))


def summary(p: Paper) -> PaperSummary:
    return PaperSummary(
        id=p.id,
        title=p.title,
        instructions=p.instructions,
        subject=SubjectRef.model_validate(p.subject) if p.subject else None,
        is_published=p.is_published,
        question_count=len(p.questions),
        total_marks=sum(q.max_marks for q in p.questions),
        created_at=p.created_at,
    )


def paper_view(user: User, paper: Paper) -> dict[str, Any]:
    """The paper with its questions; students never get model answers or rubrics."""
    view = QuestionStudentView if user.role == Role.student else QuestionOut
    return {
        **summary(paper).model_dump(),
        "questions": [view.model_validate(q) for q in paper.questions],
    }


class PaperService:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session
        self.repo = PaperRepository(session)
        self.subjects = SubjectService(session)

    async def create_from(
        self,
        owner: User,
        parsed: ParsedPaper,
        *,
        title: str | None,
        subject_id: int | None,
        fallback_title: str,
    ) -> Paper:
        if subject_id is not None:
            subject = await self.subjects.repo.get(subject_id)
            if subject is None:
                raise ValidationFailed("subject not found")
        else:
            subject = await self.subjects.match_or_create(parsed.subject)
        sid = subject.id if subject else None
        paper = await self.repo.add(
            Paper(
                owner_id=owner.id,
                subject_id=sid,
                title=(title or parsed.title or fallback_title)[:200],
                instructions=parsed.instructions[:2000],
            )
        )
        questions = QuestionRepository(self.s)
        for position, item in enumerate(parsed.questions, start=1):
            q = Question(
                owner_id=owner.id,
                subject_id=sid,
                paper_id=paper.id,
                position=position,
                title=f"{paper.title} · Q{position}"[:200],
                prompt=item.prompt,
                reference_answer=item.answer,
                max_marks=item.marks,
            )
            await questions.add(q)
            if item.points:
                await questions.replace_rubric(
                    q, [{"text": t, "marks": m, "keywords": []} for t, m in item.points]
                )
        await self.s.commit()
        paper_id = paper.id
        self.s.expire_all()
        await self.s.refresh(owner)
        return await self.get(owner, paper_id)

    async def get(self, user: User, paper_id: int) -> Paper:
        paper = await self.repo.get(paper_id)
        if paper is None or (user.role == Role.student and not paper.is_published):
            raise NotFoundError("question paper not found")
        if user.role == Role.teacher and paper.owner_id != user.id:
            raise PermissionDenied("not your question paper")
        return paper

    async def find(self, user: User, subject_id: int | None) -> list[PaperSummary]:
        owner = user.id if user.role == Role.teacher else None
        papers = await self.repo.find(owner, user.role == Role.student, subject_id)
        return [summary(p) for p in papers]

    async def update(self, user: User, paper_id: int, data: PaperUpdate) -> Paper:
        paper = await self.get(user, paper_id)
        fields = data.model_dump(exclude_unset=True)
        new_subject = fields.get("subject_id")
        if new_subject is not None and await self.subjects.repo.get(new_subject) is None:
            raise ValidationFailed("subject not found")
        for key, value in fields.items():
            if value is not None or key == "subject_id":
                setattr(paper, key, value)
        if "subject_id" in fields:
            for q in paper.questions:
                q.subject_id = new_subject
        await self.s.commit()
        self.s.expire_all()
        await self.s.refresh(user)
        return await self.get(user, paper_id)

    async def delete(self, user: User, paper_id: int) -> None:
        await self.repo.delete(await self.get(user, paper_id))
        await self.s.commit()

    # ------------------------------------------------------------ answering and totals
    async def submit(
        self, student: User, paper_id: int, body: PaperSubmit, grading: GradingService
    ) -> PaperResultOut:
        paper = await self.get(student, paper_id)
        answers = {a.question_id: a.answer.strip() for a in body.answers}
        if set(answers) - {q.id for q in paper.questions}:
            raise ValidationFailed("an answer refers to a question that is not in this paper")
        if not any(answers.values()):
            raise ValidationFailed("answer at least one question")
        for q in paper.questions:
            await grading.grade_and_store(q, answers.get(q.id, ""), student_id=student.id)
        await self.s.commit()
        return await self.my_result(student, paper_id)

    async def my_result(self, student: User, paper_id: int) -> PaperResultOut:
        paper = await self.get(student, paper_id)
        rows = await self.repo.submissions([q.id for q in paper.questions], student.id)
        latest = {sub.question_id: sub for sub, _, _ in rows}  # oldest first: latest wins
        items = []
        for n, q in enumerate(paper.questions, start=1):
            sub = latest.get(q.id)
            visible = sub is not None and not sub.needs_review
            items.append(
                PaperResultItem(
                    question_id=q.id,
                    number=n,
                    prompt=q.prompt,
                    max_marks=q.max_marks,
                    score=_score(sub) if sub is not None and visible else None,
                    under_review=bool(sub and sub.needs_review),
                    answered=bool(sub and sub.answer.strip()),
                    feedback=list(sub.feedback) if sub else [],
                )
            )
        total = round(sum(i.score or 0 for i in items), 2)
        out_of = sum(q.max_marks for q in paper.questions)
        return PaperResultOut(
            paper_id=paper.id,
            title=paper.title,
            total=total,
            out_of=out_of,
            percentage=_percent(total, out_of),
            pending_review=sum(i.under_review for i in items),
            submitted=bool(latest),
            items=items,
        )

    async def results(self, teacher: User, paper_id: int) -> PaperResultsOut:
        paper = await self.get(teacher, paper_id)
        rows = await self.repo.submissions([q.id for q in paper.questions])
        students: dict[str, dict[int, Submission]] = {}
        for sub, email, name in rows:
            if email:
                who = f"{name} ({email})" if name else email
            else:
                who = sub.student_ref or f"row {sub.id}"
            students.setdefault(who, {})[sub.question_id] = sub
        out_of = sum(q.max_marks for q in paper.questions)
        table: list[StudentResultRow] = []
        for who, subs in students.items():
            scores = [_score(subs[q.id]) if q.id in subs else None for q in paper.questions]
            total = round(sum(s or 0 for s in scores), 2)
            table.append(
                StudentResultRow(
                    student=who,
                    scores=scores,
                    total=total,
                    out_of=out_of,
                    percentage=_percent(total, out_of),
                    answered=sum(bool(s.answer.strip()) for s in subs.values()),
                    pending_review=sum(s.needs_review for s in subs.values()),
                )
            )
        table.sort(key=lambda r: (-r.total, r.student.lower()))
        totals = [r.total for r in table]
        return PaperResultsOut(
            paper_id=paper.id,
            title=paper.title,
            question_marks=[q.max_marks for q in paper.questions],
            out_of=out_of,
            students=table,
            average=round(sum(totals) / len(totals), 2) if totals else None,
            highest=max(totals) if totals else None,
            lowest=min(totals) if totals else None,
        )

    async def accept_all(self, teacher: User, paper_id: int) -> int:
        """Accept every automatic score still awaiting review on this paper."""
        paper = await self.get(teacher, paper_id)
        rows = await self.repo.submissions([q.id for q in paper.questions])
        n = 0
        for sub, _, _ in rows:
            if sub.needs_review:
                sub.final_score = sub.auto_score
                sub.needs_review = False
                sub.reviewed_at = utcnow()
                n += 1
        await self.s.commit()
        return n
