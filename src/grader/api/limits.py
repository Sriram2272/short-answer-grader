"""The process-wide rate limiter. Storage is Redis when REDIS_URL is set (shared across replicas)."""

from __future__ import annotations

from ..core.config import get_settings
from .middleware import make_limiter

_settings = get_settings()
limiter = make_limiter(_settings.rate_limit_default, _settings.redis_url)
GRADING_LIMIT = _settings.rate_limit_grading
AUTH_LIMIT = _settings.rate_limit_auth
