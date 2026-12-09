from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...core.errors import PayloadTooLarge
from ...repositories import BatchJobRepository
from ...schemas import BatchJobOut
from ...services.batch import BatchService
from ..deps import EngineDep, SessionDep, SettingsDep, Teacher, get_session_factory
from ..responses import errors

router = APIRouter(tags=["batch"])


@router.post(
    "/questions/{question_id}/batch",
    response_model=BatchJobOut,
    status_code=status.HTTP_202_ACCEPTED,
    responses=errors(401, 403, 404, 413, 422),
    summary="Upload a CSV of answers (columns: `answer`, optional `student_ref`); returns a job to poll",
)
async def upload_batch(
    question_id: int,
    user: Teacher,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
    factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
    file: Annotated[UploadFile, File(description="UTF-8 CSV")],
) -> BatchJobOut:
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise PayloadTooLarge(f"file larger than {settings.max_upload_bytes} bytes")
    svc = BatchService(session, factory, engine, settings)
    job = await svc.start(user, question_id, file.filename or "upload.csv", data)
    return BatchJobOut.model_validate(job)


@router.get(
    "/batch-jobs/{job_id}",
    response_model=BatchJobOut,
    responses=errors(401, 403, 404),
    summary="Poll a batch job's status and progress",
)
async def get_job(
    job_id: int,
    user: Teacher,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
    factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> BatchJobOut:
    return BatchJobOut.model_validate(
        await BatchService(session, factory, engine, settings).get(user, job_id)
    )


@router.get(
    "/batch-jobs",
    response_model=list[BatchJobOut],
    responses=errors(401, 403),
    summary="Your batch jobs",
)
async def list_jobs(
    user: Teacher,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[BatchJobOut]:
    jobs = await BatchJobRepository(session).find(
        None if user.role.value == "admin" else user.id, limit, offset
    )
    return [BatchJobOut.model_validate(j) for j in jobs]
