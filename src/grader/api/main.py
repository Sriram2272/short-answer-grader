"""FastAPI application factory."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.middleware import SlowAPIMiddleware

from .. import __version__
from ..core.config import Settings, get_settings
from ..core.logging import configure_logging
from ..db.session import create_all, make_engine, make_sessionmaker
from ..services.auth import bootstrap_admin
from ..services.batch import recover_stale_jobs
from ..services.engine import build_engine
from . import middleware
from .limits import limiter
from .routers import admin, auth, batch, grading, materials, papers, questions, system

DESCRIPTION = """
Hybrid automatic short-answer grading.

* **Teachers** create questions with rubrics, grade a class from a CSV in the background,
  review flagged answers and override grades, upload course notes for retrieval.
* **Students** submit answers and get a per-point breakdown with feedback.

Every grade combines a classical feature model, sentence-embedding similarity, rubric coverage and
(optionally) an LLM judge, and comes with a confidence and a *needs human review* flag.

Authenticate with `POST /api/v1/auth/token`, then send `Authorization: Bearer <token>`.
Errors share one envelope: `{"error": {"code", "message", "details", "request_id"}}`.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = make_engine(settings.database_url)
        if settings.database_url.startswith("sqlite"):
            await create_all(db)  # dev/tests; PostgreSQL is migrated by Alembic
        factory = make_sessionmaker(db)
        app.state.settings = settings
        app.state.session_factory = factory
        app.state.engine = build_engine(settings)
        if settings.embedder == "onnx":
            # Load the model now, not inside the first request or batch job.
            await asyncio.to_thread(app.state.engine.embedder.encode, ["warm up"])
        await bootstrap_admin(factory, settings)
        await recover_stale_jobs(factory)
        yield
        await db.dispose()

    app = FastAPI(
        title="Short-Answer Grader API",
        version=__version__,
        description=DESCRIPTION,
        lifespan=lifespan,
        openapi_url=f"{settings.api_prefix}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.state.limiter = limiter
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-Id",
            "X-Turnstile-Token",
            "X-Captcha-Id",
            "X-Captcha-Answer",
        ],
        expose_headers=["X-Request-Id"],
    )
    middleware.install(app)
    for r in (
        system.router,
        auth.router,
        admin.router,
        questions.router,
        papers.router,
        grading.router,
        batch.router,
        materials.router,
    ):
        app.include_router(r, prefix=settings.api_prefix)
    return app


app = create_app()
