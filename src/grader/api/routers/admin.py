"""Admin-only routes: dashboard statistics and user management."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from ...schemas import AdminPasswordReset, AdminStatsOut, AdminUserUpdate, UserOut
from ...services.admin import AdminService
from ..deps import Admin, SessionDep
from ..responses import errors

router = APIRouter(tags=["admin"])


@router.get(
    "/admin/stats",
    response_model=AdminStatsOut,
    responses=errors(401, 403),
    summary="Site-wide counts, 14-day submission trend and recent activity",
)
async def admin_stats(_: Admin, session: SessionDep) -> AdminStatsOut:
    return await AdminService(session).stats()


@router.patch(
    "/admin/users/{user_id}",
    response_model=UserOut,
    responses=errors(401, 403, 404, 422),
    summary="Change a user's name, role or active status",
)
async def admin_update_user(
    user_id: int, body: AdminUserUpdate, admin: Admin, session: SessionDep
) -> UserOut:
    return UserOut.model_validate(await AdminService(session).update_user(admin, user_id, body))


@router.post(
    "/admin/users/{user_id}/password",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=errors(401, 403, 404, 422),
    summary="Set a new password for a user",
)
async def admin_reset_password(
    user_id: int, body: AdminPasswordReset, _: Admin, session: SessionDep
) -> Response:
    await AdminService(session).reset_password(user_id, body.password)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/admin/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=errors(401, 403, 404, 422),
    summary="Delete a user (their questions and grades are deleted with them)",
)
async def admin_delete_user(user_id: int, admin: Admin, session: SessionDep) -> Response:
    await AdminService(session).delete_user(admin, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
