"""users.last_login_at for the admin dashboard

Revision ID: a1d4c7e2f9b0
Revises: ecb947de433b
Create Date: 2026-12-10 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a1d4c7e2f9b0"
down_revision: str | Sequence[str] | None = "ecb947de433b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "last_login_at")
