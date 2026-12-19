"""Keep the days the owner studied.

Revision ID: japanese_0004
Revises: japanese_0003
"""

import sqlalchemy as sa

from alembic import op

revision = "japanese_0004"
down_revision = "japanese_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "japanese_study_day",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("day", sa.String(length=10), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "day", name="uq_japanese_study_day_user_day"),
    )


def downgrade() -> None:
    op.drop_table("japanese_study_day")
