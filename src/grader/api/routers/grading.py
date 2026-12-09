from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from ...db.models import Role, Submission
from ...ml.hybrid import GradeInput
from ...ml.rubric import RubricPoint
from ...schemas import (
    AdHocGradeRequest,
    GradeOut,
    OverrideRequest,
    StudentSubmissionOut,
    SubmissionCreate,
    SubmissionOut,
)
from ...services.grading import GradingService
from ..deps import CurrentUser, EngineDep, SessionDep, SettingsDep, Student, Teacher
from ..limits import GRADING_LIMIT, limiter
from ..responses import errors

router = APIRouter(tags=["grading"])


def student_view(sub: Submission) -> StudentSubmissionOut:
    """Students see the final score only once no review is pending."""
    return StudentSubmissionOut(
        id=sub.id,
        question_id=sub.question_id,
        answer=sub.answer,
        score=sub.final_score if not sub.needs_review else None,
        max_marks=sub.max_marks,
        feedback=sub.feedback,
        breakdown=sub.breakdown,
        under_review=sub.needs_review,
        created_at=sub.created_at,
    )


@router.post(
    "/grade",
    response_model=GradeOut,
    responses=errors(401, 403, 422, 429),
    summary="Grade one answer without storing it (teacher sandbox for a question and rubric)",
)
@limiter.limit(GRADING_LIMIT)
async def grade_adhoc(
    request: Request,
    body: AdHocGradeRequest,
    _: Teacher,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
) -> GradeOut:
    rubric = [
        RubricPoint(f"p{i + 1}", p.text, p.marks, tuple(p.keywords))
        for i, p in enumerate(body.rubric)
    ] or None
    inp = GradeInput(body.question, body.reference_answer, body.answer, body.max_marks, rubric)
    return await GradingService(session, engine, settings).grade(inp)


@router.post(
    "/questions/{question_id}/submissions",
    response_model=StudentSubmissionOut,
    status_code=status.HTTP_201_CREATED,
    responses=errors(401, 403, 404, 422, 429),
    summary="Submit an answer (student); it is graded immediately",
)
@limiter.limit(GRADING_LIMIT)
async def submit(
    request: Request,
    question_id: int,
    body: SubmissionCreate,
    user: Student,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
) -> StudentSubmissionOut:
    sub = await GradingService(session, engine, settings).submit(question_id, user, body.answer)
    return student_view(sub)


@router.get(
    "/submissions/mine",
    response_model=list[StudentSubmissionOut],
    responses=errors(401, 403),
    summary="The current student's submissions with feedback",
)
async def my_submissions(
    user: Student,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[StudentSubmissionOut]:
    subs = await GradingService(session, engine, settings).list_for(
        user, limit=limit, offset=offset
    )
    return [student_view(s) for s in subs]


@router.get(
    "/submissions",
    response_model=list[SubmissionOut],
    responses=errors(401, 403),
    summary="Submissions to your questions, filterable; `needs_review=true` is the review queue",
)
async def list_submissions(
    user: Teacher,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
    question_id: int | None = None,
    needs_review: bool | None = None,
    batch_job_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[SubmissionOut]:
    subs = await GradingService(session, engine, settings).list_for(
        user,
        question_id=question_id,
        needs_review=needs_review,
        batch_job_id=batch_job_id,
        limit=limit,
        offset=offset,
    )
    return [SubmissionOut.model_validate(s) for s in subs]


@router.get(
    "/submissions/{submission_id}",
    response_model=SubmissionOut | StudentSubmissionOut,
    responses=errors(401, 403, 404),
    summary="One submission (students: only their own)",
)
async def get_submission(
    submission_id: int,
    user: CurrentUser,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
) -> SubmissionOut | StudentSubmissionOut:
    sub = await GradingService(session, engine, settings).get_visible(submission_id, user)
    return student_view(sub) if user.role == Role.student else SubmissionOut.model_validate(sub)


@router.post(
    "/submissions/{submission_id}/override",
    response_model=SubmissionOut,
    responses=errors(401, 403, 404, 422),
    summary="Set the final score with a reason (teacher review)",
)
async def override(
    submission_id: int,
    body: OverrideRequest,
    user: Teacher,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
) -> SubmissionOut:
    sub = await GradingService(session, engine, settings).override(
        submission_id, user, body.final_score, body.reason
    )
    return SubmissionOut.model_validate(sub)


@router.post(
    "/submissions/{submission_id}/accept",
    response_model=SubmissionOut,
    responses=errors(401, 403, 404),
    summary="Accept the automatic score of a flagged submission",
)
async def accept(
    submission_id: int, user: Teacher, session: SessionDep, engine: EngineDep, settings: SettingsDep
) -> SubmissionOut:
    return SubmissionOut.model_validate(
        await GradingService(session, engine, settings).accept(submission_id, user)
    )
