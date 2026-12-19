"""Create the Japanese lesson progress table.

Revision ID: japanese_0001
Revises: None
"""

import sqlalchemy as sa

from alembic import op

revision = "japanese_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "japanese_lesson_progress",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("lesson_id", sa.String(length=64), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "lesson_id", name="uq_japanese_lesson_progress_user_lesson"),
    )


def downgrade() -> None:
    op.drop_table("japanese_lesson_progress")
