"""add persistent per-user assistant rate limits

Revision ID: f3a9c2d7e1b5
Revises: e2f6a3b4c5d7
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "f3a9c2d7e1b5"
down_revision: Union[str, Sequence[str], None] = "e2f6a3b4c5d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "assistant_rate_limits",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("minute_window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("minute_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("hour_window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hour_count", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint(
            "minute_count >= 0",
            name="ck_assistant_rate_limits_minute_count_nonnegative",
        ),
        sa.CheckConstraint(
            "hour_count >= 0",
            name="ck_assistant_rate_limits_hour_count_nonnegative",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade() -> None:
    op.drop_table("assistant_rate_limits")
