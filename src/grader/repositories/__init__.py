"""Data access. Every SQL query in the application lives in this package."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import (
    BatchJob,
    Document,
    DocumentChunk,
    JobStatus,
    Question,
    Role,
    RubricPointRow,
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

    async def find(self, limit: int, offset: int) -> Sequence[User]:
        return (
            (await self.s.execute(select(User).order_by(User.id).limit(limit).offset(offset)))
            .scalars()
            .all()
        )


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
        self, owner_id: int | None, published_only: bool, limit: int, offset: int
    ) -> Sequence[Question]:
        stmt = select(Question).order_by(Question.id.desc()).limit(limit).offset(offset)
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
