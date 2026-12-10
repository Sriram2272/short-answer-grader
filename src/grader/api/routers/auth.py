from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.security import OAuth2PasswordRequestForm

from ...db.models import Role
from ...repositories import UserRepository
from ...schemas import AdminCreateUser, RegisterRequest, TokenResponse, UserOut
from ...services.auth import AuthService
from ..deps import Admin, CurrentUser, SessionDep, SettingsDep
from ..limits import AUTH_LIMIT, limiter
from ..responses import errors

router = APIRouter(tags=["auth"])


@router.post(
    "/auth/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    responses=errors(409, 422),
    summary="Create a teacher or student account",
)
@limiter.limit(AUTH_LIMIT)
async def register(
    request: Request, body: RegisterRequest, session: SessionDep, settings: SettingsDep
) -> UserOut:
    user = await AuthService(session, settings).register(
        body.email, body.password, Role(body.role), body.full_name
    )
    return UserOut.model_validate(user)


@router.post(
    "/auth/token",
    response_model=TokenResponse,
    responses=errors(401, 422),
    summary="Log in (OAuth2 password flow): form fields `username` (email) and `password`",
)
@limiter.limit(AUTH_LIMIT)
async def token(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
    settings: SettingsDep,
) -> TokenResponse:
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
