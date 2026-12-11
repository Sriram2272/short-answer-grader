"""Batch grading: a CSV upload becomes a background job whose progress clients poll.

The job runs in-process as an asyncio task with its own database session, and its state lives in the
``batch_jobs`` table, so status survives the request that created it. A crash mid-job leaves the job
``running``; ``recover_stale_jobs`` marks such jobs failed at startup. A separate worker queue
(arq/Celery on Redis) is the scale-out path and is noted in the docs.
"""

from __future__ import annotations

import asyncio
import csv
import io
import logging
from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..core.config import Settings
from ..core.errors import NotFoundError, PayloadTooLarge, PermissionDenied, ValidationFailed
from ..db.models import BatchJob, JobStatus, Role, User
from ..repositories import BatchJobRepository, QuestionRepository
from .engine import Engine
from .grading import GradingService

log = logging.getLogger(__name__)
ANSWER_COLUMNS = ("answer", "student_answer")
REF_COLUMNS = ("student_ref", "student_id", "roll_no", "name")
_tasks: set[asyncio.Task[None]] = set()  # strong references so jobs are not garbage-collected


def parse_csv(data: bytes, settings: Settings) -> list[tuple[str | None, str]]:
    """Return (student_ref, answer) rows; validates size, encoding, columns and row count."""
    if len(data) > settings.max_upload_bytes:
        raise PayloadTooLarge(f"file larger than {settings.max_upload_bytes} bytes")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise ValidationFailed("CSV must be UTF-8 encoded") from e
    reader = csv.DictReader(io.StringIO(text))
    cols = {c.strip().lower(): c for c in reader.fieldnames or []}
    answer_col = next((cols[c] for c in ANSWER_COLUMNS if c in cols), None)
    if answer_col is None:
        raise ValidationFailed(f"CSV needs an answer column (one of: {', '.join(ANSWER_COLUMNS)})")
    ref_col = next((cols[c] for c in REF_COLUMNS if c in cols), None)
    rows: list[tuple[str | None, str]] = []
    for i, row in enumerate(reader):
        if i >= settings.max_batch_rows:
            raise ValidationFailed(f"CSV has more than {settings.max_batch_rows} rows")
        answer = (row.get(answer_col) or "").strip()
        if len(answer) > settings.max_answer_chars:
            raise ValidationFailed(
                f"row {i + 2}: answer longer than {settings.max_answer_chars} characters"
            )
        ref = (row.get(ref_col) or "").strip()[:200] if ref_col else None
        rows.append((ref or None, answer))
    if not rows:
        raise ValidationFailed("CSV has no rows")
    return rows


class BatchService:
    def __init__(
        self,
        session: AsyncSession,
        factory: async_sessionmaker[AsyncSession],
        engine: Engine,
        settings: Settings,
    ) -> None:
        self.s = session
        self.factory = factory
        self.engine = engine
        self.settings = settings
        self.jobs = BatchJobRepository(session)

    async def start(self, owner: User, question_id: int, filename: str, data: bytes) -> BatchJob:
        q = await QuestionRepository(self.s).get(question_id)
        if q is None:
            raise NotFoundError("question not found")
        if owner.role != Role.admin and q.owner_id != owner.id:
            raise PermissionDenied("not your question")
        rows = parse_csv(data, self.settings)
        job = await self.jobs.add(
            BatchJob(owner_id=owner.id, question_id=q.id, filename=filename[:255], total=len(rows))
        )
        await self.s.commit()
        task = asyncio.create_task(run_job(self.factory, self.engine, self.settings, job.id, rows))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
        return job

    async def start_many(
        self,
        owner: User,
        filename: str,
        per_question: list[tuple[int, list[tuple[str | None, str]]]],
    ) -> list[BatchJob]:
        """One job per question (a whole question paper), run one after another."""
        jobs = [
            await self.jobs.add(
                BatchJob(
                    owner_id=owner.id, question_id=qid, filename=filename[:255], total=len(rows)
                )
            )
            for qid, rows in per_question
        ]
        await self.s.commit()
        plan = [(job.id, rows) for job, (_, rows) in zip(jobs, per_question, strict=True)]

        async def run_all() -> None:
            for job_id, rows in plan:
                await run_job(self.factory, self.engine, self.settings, job_id, rows)

        task = asyncio.create_task(run_all())
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
        return jobs

    async def get(self, owner: User, job_id: int) -> BatchJob:
        job = await self.jobs.get(job_id)
        if job is None or (owner.role != Role.admin and job.owner_id != owner.id):
            raise NotFoundError("job not found")
        await self.s.refresh(job)
        return job


async def run_job(
    factory: async_sessionmaker[AsyncSession],
    engine: Engine,
    settings: Settings,
    job_id: int,
    rows: list[tuple[str | None, str]],
    concurrency: int = 4,
) -> None:
    async with factory() as s:
        jobs = BatchJobRepository(s)
        job = await jobs.get(job_id)
        if job is None:
            return
        job.status = JobStatus.running
        await s.commit()
        q = await QuestionRepository(s).get(job.question_id)
        if q is None:
            await jobs.finish(job_id, JobStatus.failed, datetime.now(UTC), "question was deleted")
            await s.commit()
            return
        svc = GradingService(s, engine, settings)
        processed = failed = flagged = 0
        lock = asyncio.Lock()  # one AsyncSession must not be used concurrently
        sem = asyncio.Semaphore(concurrency)

        async def one(ref: str | None, answer: str) -> None:
            nonlocal processed, failed, flagged
            async with sem:
                try:
                    async with lock:  # retrieval reads the session
                        inp = await svc.input_for(q, answer)
                    out = await svc.grade(
                        inp
                    )  # concurrent: CPU work in threads, LLM calls in flight
                    async with lock:
                        await svc.store(q, answer, out, student_ref=ref, batch_job_id=job_id)
                        flagged += int(out.needs_review)
                except Exception:
                    log.exception("batch row failed", extra={"job_id": job_id})
                    failed += 1
                # Commit every row: live progress for pollers, and finished rows survive a crash.
                async with lock:
                    processed += 1
                    await jobs.progress(job_id, processed=processed, failed=failed, flagged=flagged)
                    await s.commit()

        try:
            await asyncio.gather(*(one(ref, ans) for ref, ans in rows))
            await jobs.progress(job_id, processed=processed, failed=failed, flagged=flagged)
            status = JobStatus.succeeded if failed < len(rows) else JobStatus.failed
            await jobs.finish(
                job_id, status, datetime.now(UTC), None if failed == 0 else f"{failed} rows failed"
            )
        except Exception as e:  # pragma: no cover - defensive: per-row errors are handled above
            log.exception("batch job crashed", extra={"job_id": job_id})
            await jobs.finish(job_id, JobStatus.failed, datetime.now(UTC), type(e).__name__)
        await s.commit()
        log.info(
            "batch job finished",
            extra={"job_id": job_id, "rows": len(rows), "failed": failed, "flagged": flagged},
        )


async def recover_stale_jobs(factory: async_sessionmaker[AsyncSession]) -> None:
    """Jobs left queued/running by a previous process will never finish: mark them failed."""
    async with factory() as s:
        await s.execute(
            update(BatchJob)
            .where(BatchJob.status.in_([JobStatus.queued, JobStatus.running]))
            .values(
                status=JobStatus.failed,
                error="interrupted by a server restart",
                finished_at=datetime.now(UTC),
            )
        )
        await s.commit()
