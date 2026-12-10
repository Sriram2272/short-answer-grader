"""Admin dashboard: site-wide statistics and user management."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import NotFoundError, ValidationFailed
from ..core.security import hash_password
from ..db.models import Role, Submission, User
from ..repositories import AdminStatsRepository, UserRepository
from ..schemas import ActivityItem, AdminStatsOut, AdminUserUpdate, DailyCount

DAYS = 14


class AdminService:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session
        self.users = UserRepository(session)
        self.stats_repo = AdminStatsRepository(session)

    # ------------------------------------------------------------ statistics
    async def stats(self, now: datetime | None = None) -> AdminStatsOut:
        r = self.stats_repo
        now = now or datetime.now(UTC)
        by_role = {role.value: 0 for role in Role} | await r.users_by_role()

        today = now.date()
        start = today - timedelta(days=DAYS - 1)
        since = datetime(start.year, start.month, start.day, tzinfo=UTC)
        per_day = {start + timedelta(days=i): 0 for i in range(DAYS)}
        for t in await r.submission_times_since(since):
            d = (t if t.tzinfo else t.replace(tzinfo=UTC)).astimezone(UTC).date()
            if d in per_day:
                per_day[d] += 1

        activity = [
            ActivityItem(
                kind="submission",
                at=at,
                needs_review=bool(flag),
                text=f"{email or ref or 'Batch upload'} answered “{title}”",
            )
            for at, flag, ref, title, email in await r.recent_submissions(8)
        ] + [
            ActivityItem(kind="user", at=u.created_at, text=f"{u.email} joined as {u.role.value}")
            for u in await r.recent_users(5)
        ]
        activity.sort(key=lambda a: _aware(a.at), reverse=True)

        return AdminStatsOut(
            users_total=sum(by_role.values()),
            users_active=await r.active_users(),
            users_by_role=by_role,
            questions=await r.questions(),
            submissions=await r.submissions(),
            needs_review=await r.submissions(Submission.needs_review.is_(True)),
            overridden=await r.submissions(Submission.overridden_by.is_not(None)),
            injection_flagged=await r.submissions(Submission.injection_flagged.is_(True)),
            documents=await r.documents(),
            batch_jobs=await r.batch_jobs_by_status(),
            mean_score=await r.mean_score(),
            submissions_per_day=[
                DailyCount(date=d.isoformat(), count=n) for d, n in sorted(per_day.items())
            ],
            recent_activity=activity[:10],
        )

    # ------------------------------------------------------------ users
    async def _get(self, user_id: int) -> User:
        user = await self.users.get(user_id)
        if user is None:
            raise NotFoundError("user not found")
        return user

    async def update_user(self, actor: User, user_id: int, body: AdminUserUpdate) -> User:
        user = await self._get(user_id)
        if user.id == actor.id and (
            (body.role is not None and body.role != Role.admin.value) or body.is_active is False
        ):
            raise ValidationFailed("you cannot demote or deactivate your own account")
        if body.full_name is not None:
            user.full_name = body.full_name.strip()
        if body.role is not None:
            user.role = Role(body.role)
        if body.is_active is not None:
            user.is_active = body.is_active
        await self.s.commit()
        await self.s.refresh(user)
        return user

    async def reset_password(self, user_id: int, password: str) -> None:
        user = await self._get(user_id)
        user.hashed_password = hash_password(password)
        await self.s.commit()

    async def delete_user(self, actor: User, user_id: int) -> None:
        user = await self._get(user_id)
        if user.id == actor.id:
            raise ValidationFailed("you cannot delete your own account")
        await self.users.delete(user)
        await self.s.commit()


def _aware(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=UTC)
