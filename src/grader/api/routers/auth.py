from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.security import OAuth2PasswordRequestForm

from ...db.models import Role
from ...repositories import UserRepository
from ...schemas import AdminCreateUser, CaptchaOut, RegisterRequest, TokenResponse, UserOut
from ...services.auth import AuthService
from ...services.captcha import new_captcha, verify_captcha
from ...services.turnstile import verify_turnstile
from ..deps import Admin, CurrentUser, SessionDep, SettingsDep
from ..limits import AUTH_LIMIT, limiter
from ..responses import errors

router = APIRouter(tags=["auth"])

TurnstileHeader = Annotated[
    str | None,
    Header(
        alias="X-Turnstile-Token",
        description="Cloudflare Turnstile token; required when the server has Turnstile enabled",
    ),
]


CaptchaIdHeader = Annotated[str | None, Header(alias="X-Captcha-Id", max_length=1000)]
CaptchaAnswerHeader = Annotated[str | None, Header(alias="X-Captcha-Answer", max_length=20)]


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get(
    "/auth/captcha",
    response_model=CaptchaOut,
    summary="A new image captcha for login and registration",
)
@limiter.limit(AUTH_LIMIT)
async def captcha(request: Request, settings: SettingsDep) -> CaptchaOut:
    captcha_id, image, _ = new_captcha(settings)
    return CaptchaOut(enabled=settings.captcha_enabled, captcha_id=captcha_id, image=image)


@router.post(
    "/auth/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    responses=errors(403, 409, 422),
    summary="Create a teacher or student account",
)
@limiter.limit(AUTH_LIMIT)
async def register(
    request: Request,
    body: RegisterRequest,
    session: SessionDep,
    settings: SettingsDep,
    turnstile_token: TurnstileHeader = None,
    captcha_id: CaptchaIdHeader = None,
    captcha_answer: CaptchaAnswerHeader = None,
) -> UserOut:
    verify_captcha(settings, captcha_id, captcha_answer)
    await verify_turnstile(settings, turnstile_token, _client_ip(request))
    user = await AuthService(session, settings).register(
        body.email, body.password, Role(body.role), body.full_name
    )
    return UserOut.model_validate(user)


@router.post(
    "/auth/token",
    response_model=TokenResponse,
    responses=errors(401, 403, 422),
    summary="Log in (OAuth2 password flow): form fields `username` (email) and `password`",
)
@limiter.limit(AUTH_LIMIT)
async def token(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
    settings: SettingsDep,
    turnstile_token: TurnstileHeader = None,
    captcha_id: CaptchaIdHeader = None,
    captcha_answer: CaptchaAnswerHeader = None,
) -> TokenResponse:
    verify_captcha(settings, captcha_id, captcha_answer)
    await verify_turnstile(settings, turnstile_token, _client_ip(request))
    access, ttl = await AuthService(session, settings).login(form.username, form.password)
    return TokenResponse(access_token=access, expires_in=ttl)


@router.get("/auth/me", response_model=UserOut, responses=errors(401), summary="The current user")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.post(
    "/admin/users",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    responses=errors(401, 403, 409, 422),
    tags=["admin"],
    summary="Create a user with any role",
)
async def admin_create_user(
    body: AdminCreateUser, _: Admin, session: SessionDep, settings: SettingsDep
) -> UserOut:
    user = await AuthService(session, settings).register(
        body.email, body.password, Role(body.role), body.full_name
    )
    return UserOut.model_validate(user)


@router.get(
    "/admin/users",
    response_model=list[UserOut],
    responses=errors(401, 403),
    tags=["admin"],
    summary="List users",
)
async def admin_list_users(
    _: Admin,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    q: Annotated[str | None, Query(max_length=200, description="Search email or name")] = None,
    role: Role | None = None,
) -> list[UserOut]:
    users = await UserRepository(session).find(limit, offset, q=q, role=role)
    return [UserOut.model_validate(u) for u in users]
