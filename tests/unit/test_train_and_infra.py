"""Training artifacts, the engine factory, caches, security helpers and logging."""

from __future__ import annotations

import json
import logging

import pytest

from grader.core.cache import MemoryResultCache
from grader.core.config import Settings
from grader.core.errors import AuthenticationFailed
from grader.core.logging import JsonFormatter, configure_logging, request_id_var
from grader.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from grader.services.engine import build_engine
from grader.train import train
from tests.unit.test_harness import synthetic

SECRET = "s" * 40


def test_train_writes_artifacts_the_engine_loads(tmp_path):
    data = tmp_path / "d.csv"
    synthetic().to_csv(data, index=False)
    meta = train(data, tmp_path / "art", "hashing")
    assert set(meta["weights"]) >= {"classical", "semantic", "rubric", "intercept"}
    assert json.loads((tmp_path / "art" / "metadata.json").read_text())["answers"] == len(
        synthetic()
    )
    engine = build_engine(
        Settings(jwt_secret=SECRET, embedder="hashing", model_dir=str(tmp_path / "art"))
    )
    assert engine.grader.classical is not None and engine.grader.fusion is not None
    assert "classical" in engine.version and "fusion" in engine.version
    weighted = build_engine(
        Settings(
            jwt_secret=SECRET,
            embedder="hashing",
            model_dir=str(tmp_path / "art"),
            fusion="weighted",
        )
    )
    assert weighted.grader.fusion is None


async def test_memory_result_cache_expires_and_bounds():
    c = MemoryResultCache(max_items=2)
    await c.set_json("a", {"x": 1}, ttl=60)
    assert await c.get_json("a") == {"x": 1} and await c.ping()
    await c.set_json("b", 1, ttl=-1)
    assert await c.get_json("b") is None
    await c.set_json("c", 1, ttl=60)
    await c.set_json("d", 1, ttl=60)  # over capacity: cleared, then stored
    assert await c.get_json("a") is None and await c.get_json("d") == 1


def test_password_hashing():
    h = hash_password("correct horse")
    assert verify_password("correct horse", h) and not verify_password("wrong", h)
    assert not verify_password("x", "not-a-bcrypt-hash")


def test_tokens_round_trip_and_reject_tampering():
    tok, ttl = create_access_token("7", "teacher", SECRET, "HS256", 5)
    claims = decode_access_token(tok, SECRET, "HS256")
    assert claims["sub"] == "7" and claims["role"] == "teacher" and ttl == 300
    with pytest.raises(AuthenticationFailed):
        decode_access_token(tok, "x" * 40, "HS256")
    expired, _ = create_access_token("7", "teacher", SECRET, "HS256", -1)
    with pytest.raises(AuthenticationFailed, match="expired"):
        decode_access_token(expired, SECRET, "HS256")


def test_settings_guard_secrets():
    with pytest.raises(ValueError, match="production"):
        Settings(environment="prod", jwt_secret="dev-only-" + "x" * 30)
    with pytest.raises(ValueError, match="32"):
        Settings(jwt_secret="short")


def test_json_logs_carry_request_id_and_redact_secrets():
    record = logging.makeLogRecord(
        {"name": "t", "levelname": "INFO", "msg": "hello", "api_key": "sk-123", "n": 3}
    )
    token = request_id_var.set("rid-1")
    try:
        out = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert out["msg"] == "hello" and out["request_id"] == "rid-1"
    assert out["api_key"] == "[redacted]" and out["n"] == 3


def test_configure_logging_installs_one_handler():
    configure_logging("DEBUG", json_output=True)
    root = logging.getLogger()
    assert len(root.handlers) == 1 and isinstance(root.handlers[0].formatter, JsonFormatter)
    configure_logging("INFO", json_output=False)


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgres://u:p@db:5432/g", "postgresql+asyncpg://u:p@db:5432/g"),
        ("postgresql://u:p@db/g", "postgresql+asyncpg://u:p@db/g"),
        ("postgresql+asyncpg://u:p@db/g", "postgresql+asyncpg://u:p@db/g"),
        ("sqlite+aiosqlite:///./x.db", "sqlite+aiosqlite:///./x.db"),
    ],
)
def test_database_url_gets_the_async_driver(given: str, expected: str) -> None:
    assert Settings(database_url=given).database_url == expected
