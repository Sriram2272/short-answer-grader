"""FastAPI dependencies: settings, engine, database session, current user and role checks."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..core.config import Settings
from ..core.errors import AuthenticationFailed, PermissionDenied
from ..core.security import decode_access_token
from ..db.models import Role, User
from ..repositories import UserRepository
from ..services.engine import Engine

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False)


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_engine(request: Request) -> Engine:
    engine: Engine = request.app.state.engine
    return engine


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    return factory


async def get_session(
    factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> AsyncIterator[AsyncSession]:
    async with factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
EngineDep = Annotated[Engine, Depends(get_engine)]


async def get_current_user(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    token: Annotated[str | None, Depends(oauth2)],
) -> User:
    if not token:
        raise AuthenticationFailed("not authenticated")
    claims = decode_access_token(
        token, settings.jwt_secret.get_secret_value(), settings.jwt_algorithm
    )
    user = await UserRepository(session).get(int(claims["sub"]))
    if user is None or not user.is_active:
        raise AuthenticationFailed("user not found or inactive")
    request.state.user_id = user.id  # used by the rate limiter key
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require(*roles: Role) -> Callable[[User], Coroutine[Any, Any, User]]:
    async def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise PermissionDenied(f"requires role: {' or '.join(r.value for r in roles)}")
        return user

    return check


Teacher = Annotated[User, Depends(require(Role.teacher, Role.admin))]
Admin = Annotated[User, Depends(require(Role.admin))]
Student = Annotated[User, Depends(require(Role.student))]
