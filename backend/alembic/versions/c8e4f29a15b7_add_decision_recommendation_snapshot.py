"""add decision recommendation snapshots

Revision ID: c8e4f29a15b7
Revises: b7c3d9e2a641
Create Date: 2026-12-19
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c8e4f29a15b7"
down_revision: Union[str, Sequence[str], None] = "b7c3d9e2a641"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "decision_recommendation_states",
        sa.Column(
            "recommendation_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column(
        "decision_recommendation_states",
        "recommendation_snapshot",
    )
