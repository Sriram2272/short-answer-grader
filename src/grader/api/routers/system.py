from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from ... import __version__
from ...schemas import AnalyticsOut, HealthOut
from ...services.analytics import AnalyticsService
from ..deps import EngineDep, SessionDep, SettingsDep, Teacher
from ..responses import errors

router = APIRouter()


@router.get(
    "/health", response_model=HealthOut, tags=["system"], summary="Liveness and dependency status"
)
async def health(session: SessionDep, engine: EngineDep, settings: SettingsDep) -> HealthOut:
    try:
        await session.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    cache_ok = await engine.cache.ping()
    g = engine.grader
    return HealthOut(
        status="ok" if db_ok and cache_ok else "degraded",
        version=__version__,
        database=db_ok,
        cache=f"{engine.cache.name}:{'ok' if cache_ok else 'down'}",
        embedder=engine.embedder.name,
        llm_provider=f"{g.judge.provider}:{g.judge.model}" if g.judge else "none",
        classical_model=g.classical is not None,
        fusion="learned" if g.fusion is not None else "weighted",
    )


@router.get(
    "/analytics",
    response_model=AnalyticsOut,
    responses=errors(401, 403),
    tags=["analytics"],
    summary="Score distribution, review and override rates, per-point coverage",
)
async def analytics(
    user: Teacher, session: SessionDep, question_id: int | None = None
) -> AnalyticsOut:
    return await AnalyticsService(session).summary(user, question_id)
