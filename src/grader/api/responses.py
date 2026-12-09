"""Documented error responses for OpenAPI: every error uses the same envelope."""

from __future__ import annotations

from typing import Any

from ..schemas import ErrorResponse

_DESCRIPTIONS = {
    401: "Missing, invalid or expired token",
    403: "Authenticated but not allowed",
    404: "Not found (or not visible to you)",
    409: "Conflicts with existing data",
    413: "Upload too large",
    422: "Validation failed",
    429: "Rate limit exceeded",
    503: "A dependency (e.g. the LLM provider) is unavailable",
}


def errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    return {c: {"model": ErrorResponse, "description": _DESCRIPTIONS[c]} for c in codes}
