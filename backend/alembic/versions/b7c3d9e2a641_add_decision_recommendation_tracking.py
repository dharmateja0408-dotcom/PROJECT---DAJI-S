"""add decision recommendation tracking

Revision ID: b7c3d9e2a641
Revises: 6a91d4c8e203
Create Date: 2026-12-19
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7c3d9e2a641"
down_revision: Union[str, Sequence[str], None] = "6a91d4c8e203"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "decision_recommendation_states",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("recommendation_id", sa.String(length=180), nullable=False),
        sa.Column("rule_id", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('accepted', 'dismissed', 'completed')",
            name="ck_decision_state_status",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "business_id",
            "recommendation_id",
            name="uq_decision_state_business_recommendation",
        ),
    )

    op.create_index(
        "ix_decision_states_business_status",
        "decision_recommendation_states",
        ["business_id", "status"],
    )

    op.create_table(
        "decision_recommendation_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("state_id", sa.UUID(), nullable=False),
        sa.Column("recommendation_id", sa.String(length=180), nullable=False),
        sa.Column("from_status", sa.String(length=20), nullable=True),
        sa.Column("to_status", sa.String(length=20), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "to_status IN ('accepted', 'dismissed', 'completed')",
            name="ck_decision_event_to_status",
        ),
        sa.CheckConstraint(
            "from_status IS NULL OR from_status IN "
            "('accepted', 'dismissed', 'completed')",
            name="ck_decision_event_from_status",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["state_id"],
            ["decision_recommendation_states.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "ix_decision_events_business_recommendation",
        "decision_recommendation_events",
        ["business_id", "recommendation_id"],
    )
    op.create_index(
        "ix_decision_events_state_created",
        "decision_recommendation_events",
        ["state_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_decision_events_state_created",
        table_name="decision_recommendation_events",
    )
    op.drop_index(
        "ix_decision_events_business_recommendation",
        table_name="decision_recommendation_events",
    )
    op.drop_table("decision_recommendation_events")

    op.drop_index(
        "ix_decision_states_business_status",
        table_name="decision_recommendation_states",
    )
    op.drop_table("decision_recommendation_states")
