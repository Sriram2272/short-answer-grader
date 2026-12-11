"""subjects, question papers, and question.subject_id / paper_id / position

Revision ID: b7e2d9c4a1f3
Revises: a1d4c7e2f9b0
Create Date: 2026-12-11 11:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7e2d9c4a1f3"
down_revision: str | Sequence[str] | None = "a1d4c7e2f9b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "subjects",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_subjects_code"), "subjects", ["code"], unique=True)
    op.create_table(
        "papers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("is_published", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_papers_owner_id"), "papers", ["owner_id"])
    op.create_index(op.f("ix_papers_subject_id"), "papers", ["subject_id"])
    op.add_column("questions", sa.Column("subject_id", sa.Integer(), nullable=True))
    op.add_column("questions", sa.Column("paper_id", sa.Integer(), nullable=True))
    op.add_column("questions", sa.Column("position", sa.Integer(), nullable=True))
    op.create_index(op.f("ix_questions_subject_id"), "questions", ["subject_id"])
    op.create_index(op.f("ix_questions_paper_id"), "questions", ["paper_id"])
    op.create_foreign_key(
        "fk_questions_subject_id",
        "questions",
        "subjects",
        ["subject_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_questions_paper_id", "questions", "papers", ["paper_id"], ["id"], ondelete="CASCADE"
    )


def downgrade() -> None:
    op.drop_constraint("fk_questions_paper_id", "questions", type_="foreignkey")
    op.drop_constraint("fk_questions_subject_id", "questions", type_="foreignkey")
    op.drop_index(op.f("ix_questions_paper_id"), table_name="questions")
    op.drop_index(op.f("ix_questions_subject_id"), table_name="questions")
    op.drop_column("questions", "position")
    op.drop_column("questions", "paper_id")
    op.drop_column("questions", "subject_id")
    op.drop_index(op.f("ix_papers_subject_id"), table_name="papers")
    op.drop_index(op.f("ix_papers_owner_id"), table_name="papers")
    op.drop_table("papers")
    op.drop_index(op.f("ix_subjects_code"), table_name="subjects")
    op.drop_table("subjects")
