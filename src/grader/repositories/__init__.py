"""Data access. Every SQL query in the application lives in this package."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import (
    BatchJob,
    Document,
    DocumentChunk,
    JobStatus,
    Paper,
    Question,
    Role,
    RubricPointRow,
    Subject,
    Submission,
    User,
)


class UserRepository:
    def __init__(self, s: AsyncSession) -> None:
        self.s = s

    async def get(self, user_id: int) -> User | None:
        return await self.s.get(User, user_id)

    async def by_email(self, email: str) -> User | None:
        return (
            await self.s.execute(select(User).where(User.email == email.lower()))
        ).scalar_one_or_none()

    async def add(self, email: str, hashed_password: str, role: Role, full_name: str = "") -> User:
        user = User(
            email=email.lower(), hashed_password=hashed_password, role=role, full_name=full_name
        )
        self.s.add(user)
        await self.s.flush()
        return user

    async def count(self) -> int:
        return int((await self.s.execute(select(func.count(User.id)))).scalar_one())

    async def find(
        self, limit: int, offset: int, q: str | None = None, role: Role | None = None
    ) -> Sequence[User]:
        stmt = select(User)
        if q:
            like = f"%{q.lower()}%"
            stmt = stmt.where(
                or_(func.lower(User.email).like(like), func.lower(User.full_name).like(like))
            )
        if role is not None:
            stmt = stmt.where(User.role == role)
        stmt = stmt.order_by(User.id).limit(limit).offset(offset)
        return (await self.s.execute(stmt)).scalars().all()

    async def delete(self, user: User) -> None:
        await self.s.delete(user)


class AdminStatsRepository:
    """Site-wide counts for the admin dashboard."""

    def __init__(self, s: AsyncSession) -> None:
        self.s = s

    async def _count(self, *where: Any, model: Any = Submission) -> int:
        stmt = select(func.count()).select_from(model)
        if where:
            stmt = stmt.where(*where)
        return int((await self.s.execute(stmt)).scalar_one())

    async def users_by_role(self) -> dict[str, int]:
        rows = await self.s.execute(select(User.role, func.count(User.id)).group_by(User.role))
        return {r.value: int(n) for r, n in rows.all()}

    async def active_users(self) -> int:
        return await self._count(User.is_active.is_(True), model=User)

    async def questions(self) -> int:
        return await self._count(model=Question)

    async def documents(self) -> int:
        return await self._count(model=Document)

    async def submissions(self, *where: Any) -> int:
        return await self._count(*where)

    async def batch_jobs_by_status(self) -> dict[str, int]:
        rows = await self.s.execute(
            select(BatchJob.status, func.count(BatchJob.id)).group_by(BatchJob.status)
        )
        return {st.value: int(n) for st, n in rows.all()}

    async def mean_score(self) -> float | None:
        score = func.coalesce(Submission.final_score, Submission.auto_score)
        stmt = select(func.avg(score / Submission.max_marks)).where(
            score.is_not(None), Submission.max_marks > 0
        )
        v = (await self.s.execute(stmt)).scalar_one()
        return None if v is None else float(v)

    async def submission_times_since(self, since: datetime) -> Sequence[datetime]:
        stmt = select(Submission.created_at).where(Submission.created_at >= since)
        return (await self.s.execute(stmt)).scalars().all()

    async def recent_submissions(self, limit: int) -> Sequence[Any]:
        stmt = (
            select(
                Submission.created_at,
                Submission.needs_review,
                Submission.student_ref,
                Question.title,
                User.email,
            )
            .join(Question, Submission.question_id == Question.id)
            .outerjoin(User, Submission.student_id == User.id)
            .order_by(Submission.created_at.desc())
            .limit(limit)
        )
        return (await self.s.execute(stmt)).all()

    async def recent_users(self, limit: int) -> Sequence[User]:
        stmt = select(User).order_by(User.created_at.desc()).limit(limit)
        return (await self.s.execute(stmt)).scalars().all()


class QuestionRepository:
    def __init__(self, s: AsyncSession) -> None:
        self.s = s

    async def get(self, question_id: int) -> Question | None:
        return await self.s.get(Question, question_id)

    async def add(self, q: Question) -> Question:
        self.s.add(q)
        await self.s.flush()
        await self.s.refresh(q, ["rubric"])
        return q

    async def find(
        self,
        owner_id: int | None,
        published_only: bool,
        limit: int,
        offset: int,
        subject_id: int | None = None,
    ) -> Sequence[Question]:
        stmt = select(Question).order_by(Question.id.desc()).limit(limit).offset(offset)
        if subject_id is not None:
            stmt = stmt.where(Question.subject_id == subject_id)
        if published_only:
            stmt = stmt.where(Question.paper_id.is_(None))  # paper questions are taken as a paper
        if owner_id is not None:
            stmt = stmt.where(Question.owner_id == owner_id)
        if published_only:
            stmt = stmt.where(Question.is_published.is_(True))
        return (await self.s.execute(stmt)).scalars().all()

    async def replace_rubric(self, q: Question, points: list[dict[str, Any]]) -> None:
        q.rubric.clear()
        await self.s.flush()
        for i, p in enumerate(points):
            q.rubric.append(
                RubricPointRow(position=i, text=p["text"], marks=p["marks"], keywords=p["keywords"])
            )
        await self.s.flush()

    async def delete(self, q: Question) -> None:
        await self.s.delete(q)


class SubmissionRepository:
    def __init__(self, s: AsyncSession) -> None:
        self.s = s

    async def get(self, submission_id: int) -> Submission | None:
        return await self.s.get(Submission, submission_id)

    async def add(self, sub: Submission) -> Submission:
        self.s.add(sub)
        await self.s.flush()
        return sub

    async def find(
        self,
        *,
        question_id: int | None = None,
        student_id: int | None = None,
        owner_id: int | None = None,
        needs_review: bool | None = None,
        batch_job_id: int | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[Submission]:
        stmt = select(Submission).order_by(Submission.id.desc()).limit(limit).offset(offset)
        if owner_id is not None:
            stmt = stmt.join(Question, Submission.question_id == Question.id).where(
                Question.owner_id == owner_id
            )
        if question_id is not None:
            stmt = stmt.where(Submission.question_id == question_id)
        if student_id is not None:
            stmt = stmt.where(Submission.student_id == student_id)
        if needs_review is not None:
            stmt = stmt.where(Submission.needs_review.is_(needs_review))
        if batch_job_id is not None:
            stmt = stmt.where(Submission.batch_job_id == batch_job_id)
        return (await self.s.execute(stmt)).scalars().all()

    async def for_analytics(
        self, owner_id: int | None, question_id: int | None
    ) -> Sequence[Submission]:
        stmt = select(Submission).where(Submission.auto_score.is_not(None))
        if owner_id is not None:
            stmt = stmt.join(Question, Submission.question_id == Question.id).where(
                Question.owner_id == owner_id
            )
        if question_id is not None:
            stmt = stmt.where(Submission.question_id == question_id)
        return (await self.s.execute(stmt)).scalars().all()


class BatchJobRepository:
    def __init__(self, s: AsyncSession) -> None:
        self.s = s

    async def get(self, job_id: int) -> BatchJob | None:
        return await self.s.get(BatchJob, job_id)

    async def add(self, job: BatchJob) -> BatchJob:
        self.s.add(job)
        await self.s.flush()
        return job

    async def progress(self, job_id: int, *, processed: int, failed: int, flagged: int) -> None:
        await self.s.execute(
            update(BatchJob)
            .where(BatchJob.id == job_id)
            .values(processed=processed, failed=failed, flagged=flagged)
        )

    async def finish(
        self, job_id: int, status: JobStatus, finished_at: datetime, error: str | None = None
    ) -> None:
        await self.s.execute(
            update(BatchJob)
            .where(BatchJob.id == job_id)
            .values(status=status, finished_at=finished_at, error=error)
        )

    async def find(self, owner_id: int | None, limit: int, offset: int) -> Sequence[BatchJob]:
        stmt = select(BatchJob).order_by(BatchJob.id.desc()).limit(limit).offset(offset)
        if owner_id is not None:
            stmt = stmt.where(BatchJob.owner_id == owner_id)
        return (await self.s.execute(stmt)).scalars().all()


class DocumentRepository:
    def __init__(self, s: AsyncSession) -> None:
        self.s = s

    async def add(self, doc: Document, chunks: list[DocumentChunk]) -> Document:
        self.s.add(doc)
        await self.s.flush()
        for c in chunks:
            c.document_id = doc.id
        self.s.add_all(chunks)
        await self.s.flush()
        return doc

    async def find(self, owner_id: int) -> Sequence[Document]:
        stmt = select(Document).where(Document.owner_id == owner_id).order_by(Document.id.desc())
        return (await self.s.execute(stmt)).scalars().all()

    async def get(self, doc_id: int) -> Document | None:
        return await self.s.get(Document, doc_id)

    async def delete(self, doc: Document) -> None:
        await self.s.delete(doc)

    async def chunks_for_owner(
        self, owner_id: int, embedder: str
    ) -> Sequence[tuple[DocumentChunk, str]]:
        stmt = (
            select(DocumentChunk, Document.filename)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(Document.owner_id == owner_id, Document.embedder == embedder)
            .order_by(DocumentChunk.id)
        )
        return [(c, f) for c, f in (await self.s.execute(stmt)).all()]


class SubjectRepository:
    def __init__(self, s: AsyncSession) -> None:
        self.s = s

    async def get(self, subject_id: int) -> Subject | None:
        return await self.s.get(Subject, subject_id)

    async def by_code(self, code: str) -> Subject | None:
        stmt = select(Subject).where(func.upper(Subject.code) == code.upper())
        return (await self.s.execute(stmt)).scalar_one_or_none()

    async def add(self, subject: Subject) -> Subject:
        self.s.add(subject)
        await self.s.flush()
        return subject

    async def find(self) -> Sequence[Subject]:
        return (await self.s.execute(select(Subject).order_by(Subject.code))).scalars().all()

    async def counts(self, model: type[Question] | type[Paper]) -> dict[int, int]:
        stmt = select(model.subject_id, func.count()).group_by(model.subject_id)
        if model is Question:
            stmt = stmt.where(Question.paper_id.is_(None))
        return {int(k): int(n) for k, n in (await self.s.execute(stmt)).all() if k is not None}

    async def delete(self, subject: Subject) -> None:
        for model in (Question, Paper):
            await self.s.execute(
                update(model).where(model.subject_id == subject.id).values(subject_id=None)
            )
        await self.s.delete(subject)


class PaperRepository:
    def __init__(self, s: AsyncSession) -> None:
        self.s = s

    async def get(self, paper_id: int) -> Paper | None:
        return await self.s.get(Paper, paper_id, populate_existing=True)

    async def add(self, paper: Paper) -> Paper:
        self.s.add(paper)
        await self.s.flush()
        return paper

    async def find(
        self, owner_id: int | None, published_only: bool, subject_id: int | None
    ) -> Sequence[Paper]:
        stmt = select(Paper).order_by(Paper.id.desc()).limit(200)
        if owner_id is not None:
            stmt = stmt.where(Paper.owner_id == owner_id)
        if published_only:
            stmt = stmt.where(Paper.is_published.is_(True))
        if subject_id is not None:
            stmt = stmt.where(Paper.subject_id == subject_id)
        return (await self.s.execute(stmt)).scalars().all()

    async def delete(self, paper: Paper) -> None:
        await self.s.delete(paper)

    async def submissions(
        self, question_ids: Sequence[int], student_id: int | None = None
    ) -> Sequence[tuple[Submission, str | None, str | None]]:
        """(submission, student email, student name) for these questions, oldest first."""
        stmt = (
            select(Submission, User.email, User.full_name)
            .outerjoin(User, Submission.student_id == User.id)
            .where(Submission.question_id.in_(question_ids))
            .order_by(Submission.id)
        )
        if student_id is not None:
            stmt = stmt.where(Submission.student_id == student_id)
        return [(sub, e, n) for sub, e, n in (await self.s.execute(stmt)).all()]
