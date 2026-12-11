from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from ...db.models import Role
from ...schemas import QuestionCreate, QuestionOut, QuestionStudentView, QuestionUpdate
from ...services.questions import QuestionService
from ..deps import CurrentUser, SessionDep, Teacher
from ..responses import errors

router = APIRouter(prefix="/questions", tags=["questions"])


@router.post(
    "",
    response_model=QuestionOut,
    status_code=status.HTTP_201_CREATED,
    responses=errors(401, 403, 422),
    summary="Create a question with its rubric (teacher)",
)
async def create_question(body: QuestionCreate, user: Teacher, session: SessionDep) -> QuestionOut:
    return QuestionOut.model_validate(await QuestionService(session).create(user, body))


@router.get(
    "",
    response_model=list[QuestionOut] | list[QuestionStudentView],
    responses=errors(401),
    summary="List questions: teachers see their own (with rubric), students see published ones",
)
async def list_questions(
    user: CurrentUser,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    mine: bool = False,
    subject_id: int | None = None,
) -> list[QuestionOut] | list[QuestionStudentView]:
    qs = await QuestionService(session).find(user, limit, offset, mine, subject_id)
    if user.role == Role.student:
        return [QuestionStudentView.model_validate(q) for q in qs]
    return [QuestionOut.model_validate(q) for q in qs]


@router.get(
    "/{question_id}",
    response_model=QuestionOut | QuestionStudentView,
    responses=errors(401, 404),
    summary="Get a question (students do not see the reference answer or rubric)",
)
async def get_question(
    question_id: int, user: CurrentUser, session: SessionDep
) -> QuestionOut | QuestionStudentView:
    q = await QuestionService(session).get(user, question_id)
    if user.role == Role.student:
        return QuestionStudentView.model_validate(q)
    return QuestionOut.model_validate(q)


@router.patch(
    "/{question_id}",
    response_model=QuestionOut,
    responses=errors(401, 403, 404, 422),
    summary="Update a question or replace its rubric (owner)",
)
async def update_question(
    question_id: int, body: QuestionUpdate, user: Teacher, session: SessionDep
) -> QuestionOut:
    return QuestionOut.model_validate(
        await QuestionService(session).update(user, question_id, body)
    )


@router.delete(
    "/{question_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=errors(401, 403, 404),
    summary="Delete a question and its submissions (owner)",
)
async def delete_question(question_id: int, user: Teacher, session: SessionDep) -> Response:
    await QuestionService(session).delete(user, question_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
