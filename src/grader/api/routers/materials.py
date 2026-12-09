from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Query, Request, Response, UploadFile, status

from ...core.errors import PayloadTooLarge
from ...schemas import DocumentOut, DraftOut, DraftRequest, RetrievedPassage
from ...services.materials import MaterialService
from ..deps import EngineDep, SessionDep, SettingsDep, Teacher
from ..limits import GRADING_LIMIT, limiter
from ..responses import errors

router = APIRouter(prefix="/materials", tags=["course material (RAG)"])


@router.post(
    "",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
    responses=errors(401, 403, 413, 422),
    summary="Upload course notes (.txt, .md, .pdf); they are chunked and embedded for retrieval",
)
async def upload(
    user: Teacher,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
) -> DocumentOut:
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise PayloadTooLarge(f"file larger than {settings.max_upload_bytes} bytes")
    doc = await MaterialService(session, engine, settings).upload(
        user, file.filename or "notes.txt", data
    )
    return DocumentOut.model_validate(doc)


@router.get(
    "",
    response_model=list[DocumentOut],
    responses=errors(401, 403),
    summary="Your uploaded material",
)
async def list_documents(
    user: Teacher, session: SessionDep, engine: EngineDep, settings: SettingsDep
) -> list[DocumentOut]:
    return [
        DocumentOut.model_validate(d)
        for d in await MaterialService(session, engine, settings).find(user)
    ]


@router.delete(
    "/{doc_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=errors(401, 403, 404),
    summary="Delete a document",
)
async def delete_document(
    doc_id: int, user: Teacher, session: SessionDep, engine: EngineDep, settings: SettingsDep
) -> Response:
    await MaterialService(session, engine, settings).delete(user, doc_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/search",
    response_model=list[RetrievedPassage],
    responses=errors(401, 403),
    summary="Retrieve the passages most similar to a query",
)
async def search(
    user: Teacher,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
    q: Annotated[str, Query(min_length=1, max_length=1000)],
    k: Annotated[int, Query(ge=1, le=10)] = 4,
) -> list[RetrievedPassage]:
    return await MaterialService(session, engine, settings).search(user, q, k)


@router.post(
    "/draft",
    response_model=DraftOut,
    responses=errors(401, 403, 422, 429, 503),
    summary="Draft a grounded model answer and rubric for a question from your material (needs an LLM)",
)
@limiter.limit(GRADING_LIMIT)
async def draft(
    request: Request,
    body: DraftRequest,
    user: Teacher,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
) -> DraftOut:
    return await MaterialService(session, engine, settings).draft(
        user, body.question, body.total_marks, body.top_k
    )
