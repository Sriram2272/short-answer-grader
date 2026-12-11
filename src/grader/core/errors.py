"""Domain errors. The API layer maps each to an HTTP status in one place."""

from __future__ import annotations


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, *, details: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class ValidationFailed(AppError):
    status_code = 422
    code = "validation_failed"


class AuthenticationFailed(AppError):
    status_code = 401
    code = "authentication_failed"


class PermissionDenied(AppError):
    status_code = 403
    code = "permission_denied"


class CaptchaFailed(AppError):
    status_code = 403
    code = "captcha_failed"


class PayloadTooLarge(AppError):
    status_code = 413
    code = "payload_too_large"


class LLMUnavailable(AppError):
    """The configured LLM judge could not produce a grade; callers degrade to the other components."""

    status_code = 503
    code = "llm_unavailable"
