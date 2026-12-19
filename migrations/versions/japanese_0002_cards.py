"""Add the spaced repetition cards.

Revision ID: japanese_0002
Revises: japanese_0001
"""

import sqlalchemy as sa

from alembic import op

revision = "japanese_0002"
down_revision = "japanese_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "japanese_card",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("card_id", sa.String(length=64), nullable=False),
        sa.Column("stage", sa.Integer(), nullable=False),
        sa.Column("lapses", sa.Integer(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "card_id", name="uq_japanese_card_user_card"),
    )


def downgrade() -> None:
    op.drop_table("japanese_card")
