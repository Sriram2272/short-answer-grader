"""Registration, login and bootstrap of the first admin."""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..core.config import Settings
from ..core.errors import AuthenticationFailed, ConflictError
from ..core.security import create_access_token, hash_password, verify_password
from ..db.models import Role, User, utcnow
from ..repositories import UserRepository

log = logging.getLogger(__name__)
# A real hash, so login takes the same time whether or not the email exists (no user enumeration).
_DUMMY_HASH = hash_password("timing-equaliser")


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.s = session
        self.settings = settings
        self.users = UserRepository(session)

    async def register(self, email: str, password: str, role: Role, full_name: str = "") -> User:
        if await self.users.by_email(email):
            raise ConflictError("email already registered")
        user = await self.users.add(email, hash_password(password), role, full_name)
        await self.s.commit()
        return user

    async def login(self, email: str, password: str) -> tuple[str, int]:
        user = await self.users.by_email(email)
        ok = verify_password(password, user.hashed_password if user else _DUMMY_HASH)
        if user is None or not ok or not user.is_active:
            raise AuthenticationFailed("incorrect email or password")
        user.last_login_at = utcnow()
        await self.s.commit()
        return create_access_token(
            str(user.id),
            user.role.value,
            self.settings.jwt_secret.get_secret_value(),
            self.settings.jwt_algorithm,
            self.settings.access_token_minutes,
        )


async def bootstrap_admin(factory: async_sessionmaker[AsyncSession], settings: Settings) -> None:
    if not (settings.bootstrap_admin_email and settings.bootstrap_admin_password):
        return
    async with factory() as s:
        users = UserRepository(s)
        if await users.by_email(settings.bootstrap_admin_email):
            return
        await users.add(
            settings.bootstrap_admin_email,
            hash_password(settings.bootstrap_admin_password.get_secret_value()),
            Role.admin,
            "Administrator",
        )
        await s.commit()
        log.info("bootstrap admin created")
