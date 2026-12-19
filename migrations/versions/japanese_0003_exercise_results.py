"""Keep the answers to lesson exercises.

Revision ID: japanese_0003
Revises: japanese_0002
"""

import sqlalchemy as sa

from alembic import op

revision = "japanese_0003"
down_revision = "japanese_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "japanese_exercise_result",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("lesson_id", sa.String(length=64), nullable=False),
        sa.Column("exercise_key", sa.String(length=32), nullable=False),
        sa.Column("correct", sa.Boolean(), nullable=False),
        sa.Column("answer", sa.String(length=300), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "lesson_id", "exercise_key", name="uq_japanese_exercise_result_user_task"
        ),
    )


def downgrade() -> None:
    op.drop_table("japanese_exercise_result")
