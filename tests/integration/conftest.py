"""A fresh app (with its own in-memory database) per test, driven over HTTP with httpx."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from grader.api.main import create_app
from grader.core.config import Settings

QUESTION = {
    "title": "Stacks",
    "prompt": "What is a stack?",
    "reference_answer": "A stack is last in first out. Elements are pushed and popped at the top.",
    "max_marks": 4,
    "rubric": [
        {"text": "A stack is last in first out (LIFO)", "marks": 2, "keywords": ["last", "first"]},
        {"text": "Push and pop happen at the top", "marks": 2, "keywords": ["push", "pop", "top"]},
    ],
}


class Api:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.c = client

    async def user(
        self, email: str, role: str = "teacher", password: str = "password123"
    ) -> dict[str, str]:
        r = await self.c.post(
            "/api/v1/auth/register", json={"email": email, "password": password, "role": role}
        )
        assert r.status_code == 201, r.text
        r = await self.c.post("/api/v1/auth/token", data={"username": email, "password": password})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    async def question(self, headers: dict[str, str], **overrides: Any) -> dict[str, Any]:
        r = await self.c.post("/api/v1/questions", json=QUESTION | overrides, headers=headers)
        assert r.status_code == 201, r.text
        return dict(r.json())


@pytest.fixture
def settings(tmp_path) -> Settings:
    # A file database: each session gets its own connection, as with PostgreSQL in production.
    return Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        bootstrap_admin_email="admin@example.com",
        bootstrap_admin_password="adminpass123",
    )


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


@pytest.fixture
def api(client: httpx.AsyncClient) -> Api:
    return Api(client)
