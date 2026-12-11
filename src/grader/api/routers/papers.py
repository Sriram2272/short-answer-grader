"""Subjects and question papers."""

from __future__ import annotations

import csv
import io
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...core.config import Settings
from ...core.errors import PayloadTooLarge, ValidationFailed
from ...db.models import Role
from ...schemas import (
    BatchJobOut,
    PaperOut,
    PaperResultOut,
    PaperResultsOut,
    PaperStudentOut,
    PaperSubmit,
    PaperSummary,
    PaperUpdate,
    SubjectCreate,
    SubjectOut,
)
from ...services.batch import BatchService
from ...services.grading import GradingService
from ...services.paper_parser import parse_paper, read_text
from ...services.papers import PaperService, SubjectService, paper_view
from ..deps import (
    CurrentUser,
    EngineDep,
    SessionDep,
    SettingsDep,
    Student,
    Teacher,
    get_session_factory,
)
from ..limits import GRADING_LIMIT, limiter
from ..responses import errors

router = APIRouter()
REF_COLUMNS = ("student_ref", "student_id", "roll_no", "name")


async def _read(file: UploadFile, settings: Settings) -> bytes:
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise PayloadTooLarge(f"file larger than {settings.max_upload_bytes} bytes")
    return data


# ------------------------------------------------------------------ subjects
@router.get(
    "/subjects",
    response_model=list[SubjectOut],
    responses=errors(401),
    tags=["subjects"],
    summary="All subjects with their question and paper counts",
)
async def list_subjects(_: CurrentUser, session: SessionDep) -> list[SubjectOut]:
    return await SubjectService(session).find()


@router.post(
    "/subjects",
    response_model=SubjectOut,
    status_code=status.HTTP_201_CREATED,
    responses=errors(401, 403, 409, 422),
    tags=["subjects"],
    summary="Add a subject (teacher)",
)
async def create_subject(body: SubjectCreate, _: Teacher, session: SessionDep) -> SubjectOut:
    subject = await SubjectService(session).create(body)
    return SubjectOut(id=subject.id, code=subject.code, name=subject.name)


@router.delete(
    "/subjects/{subject_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=errors(401, 403, 404),
    tags=["subjects"],
    summary="Delete a subject; its questions and papers become unclassified",
)
async def delete_subject(subject_id: int, _: Teacher, session: SessionDep) -> Response:
    await SubjectService(session).delete(subject_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ papers
@router.post(
    "/papers/upload",
    response_model=PaperOut,
    status_code=status.HTTP_201_CREATED,
    responses=errors(401, 403, 413, 422),
    tags=["papers"],
    summary="Upload a question paper (.txt, .md, .pdf, .docx) with model answers and marks",
)
async def upload_paper(
    user: Teacher,
    session: SessionDep,
    settings: SettingsDep,
    file: Annotated[UploadFile, File(description="Question paper")],
    title: Annotated[str | None, Form(max_length=200)] = None,
    subject_id: Annotated[int | None, Form()] = None,
) -> PaperOut:
    name = file.filename or "paper.txt"
    parsed = parse_paper(read_text(name, await _read(file, settings)))
    paper = await PaperService(session).create_from(
        user,
        parsed,
        title=(title or "").strip() or None,
        subject_id=subject_id,
        fallback_title=name.rsplit(".", 1)[0],
    )
    return PaperOut.model_validate(paper_view(user, paper))


@router.get(
    "/papers",
    response_model=list[PaperSummary],
    responses=errors(401),
    tags=["papers"],
    summary="Question papers: teachers see their own, students see published ones",
)
async def list_papers(
    user: CurrentUser, session: SessionDep, subject_id: int | None = None
) -> list[PaperSummary]:
    return await PaperService(session).find(user, subject_id)


@router.get(
    "/papers/{paper_id}",
    response_model=PaperOut | PaperStudentOut,
    responses=errors(401, 403, 404),
    tags=["papers"],
    summary="A paper with its questions (students do not see model answers)",
)
async def get_paper(
    paper_id: int, user: CurrentUser, session: SessionDep
) -> PaperOut | PaperStudentOut:
    data = paper_view(user, await PaperService(session).get(user, paper_id))
    if user.role == Role.student:
        return PaperStudentOut.model_validate(data)
    return PaperOut.model_validate(data)


@router.patch(
    "/papers/{paper_id}",
    response_model=PaperOut,
    responses=errors(401, 403, 404, 422),
    tags=["papers"],
    summary="Rename, re-classify, publish or unpublish a paper",
)
async def update_paper(
    paper_id: int, body: PaperUpdate, user: Teacher, session: SessionDep
) -> PaperOut:
    paper = await PaperService(session).update(user, paper_id, body)
    return PaperOut.model_validate(paper_view(user, paper))


@router.delete(
    "/papers/{paper_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=errors(401, 403, 404),
    tags=["papers"],
    summary="Delete a paper, its questions and their answers",
)
async def delete_paper(paper_id: int, user: Teacher, session: SessionDep) -> Response:
    await PaperService(session).delete(user, paper_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/papers/{paper_id}/submissions",
    response_model=PaperResultOut,
    status_code=status.HTTP_201_CREATED,
    responses=errors(401, 403, 404, 422, 429),
    tags=["papers"],
    summary="Submit answers to a whole paper (student); graded immediately",
)
@limiter.limit(GRADING_LIMIT)
async def submit_paper(
    request: Request,
    paper_id: int,
    body: PaperSubmit,
    user: Student,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
) -> PaperResultOut:
    grading = GradingService(session, engine, settings)
    return await PaperService(session).submit(user, paper_id, body, grading)


@router.get(
    "/papers/{paper_id}/my-result",
    response_model=PaperResultOut,
    responses=errors(401, 403, 404),
    tags=["papers"],
    summary="The current student's marks and total on a paper",
)
async def my_result(paper_id: int, user: Student, session: SessionDep) -> PaperResultOut:
    return await PaperService(session).my_result(user, paper_id)


@router.get(
    "/papers/{paper_id}/results",
    response_model=PaperResultsOut,
    responses=errors(401, 403, 404),
    tags=["papers"],
    summary="Every student's marks per question and total (teacher)",
)
async def results(paper_id: int, user: Teacher, session: SessionDep) -> PaperResultsOut:
    return await PaperService(session).results(user, paper_id)


@router.post(
    "/papers/{paper_id}/accept",
    responses=errors(401, 403, 404),
    tags=["papers"],
    summary="Accept all automatic scores still awaiting review on a paper",
)
async def accept_all(paper_id: int, user: Teacher, session: SessionDep) -> dict[str, int]:
    return {"accepted": await PaperService(session).accept_all(user, paper_id)}


@router.post(
    "/papers/{paper_id}/batch",
    response_model=list[BatchJobOut],
    status_code=status.HTTP_202_ACCEPTED,
    responses=errors(401, 403, 404, 413, 422),
    tags=["papers"],
    summary="Grade a whole class: CSV with `student_ref` and columns `q1`, `q2`, ...",
)
async def batch_paper(
    paper_id: int,
    user: Teacher,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
    factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
    file: Annotated[UploadFile, File(description="UTF-8 CSV")],
) -> list[BatchJobOut]:
    paper = await PaperService(session).get(user, paper_id)
    try:
        text = (await _read(file, settings)).decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise ValidationFailed("CSV must be UTF-8 encoded") from e
    reader = csv.DictReader(io.StringIO(text))
    cols = {c.strip().lower(): c for c in reader.fieldnames or []}
    ref_col = next((cols[c] for c in REF_COLUMNS if c in cols), None)
    q_cols = [cols.get(f"q{n}") for n in range(1, len(paper.questions) + 1)]
    if ref_col is None or not any(q_cols):
        raise ValidationFailed("CSV needs a student_ref column and answer columns q1, q2, ...")
    rows = list(reader)
    if not rows:
        raise ValidationFailed("CSV has no rows")
    if len(rows) * len(paper.questions) > settings.max_batch_rows:
        raise ValidationFailed("too many answers in one upload")
    per_question: list[tuple[int, list[tuple[str | None, str]]]] = []
    for q, col in zip(paper.questions, q_cols, strict=True):
        if col is None:
            continue
        answers: list[tuple[str | None, str]] = [
            (
                (row.get(ref_col) or f"row {i + 2}").strip()[:200],
                (row.get(col) or "").strip()[: settings.max_answer_chars],
            )
            for i, row in enumerate(rows)
        ]
        per_question.append((q.id, answers))
    jobs = await BatchService(session, factory, engine, settings).start_many(
        user, file.filename or "paper.csv", per_question
    )
    return [BatchJobOut.model_validate(j) for j in jobs]
