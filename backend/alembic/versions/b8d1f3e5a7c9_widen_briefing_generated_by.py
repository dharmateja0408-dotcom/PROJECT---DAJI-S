"""widen owner_briefings.generated_by for user UUID attribution

Revision ID: b8d1f3e5a7c9
Revises: a7c9e2d4f6b8
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b8d1f3e5a7c9"
down_revision: Union[str, Sequence[str], None] = "a7c9e2d4f6b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "owner_briefings",
        "generated_by",
        existing_type=sa.String(40),
        type_=sa.String(80),
        existing_nullable=False,
        existing_server_default="system",
    )


def downgrade() -> None:
    too_long = op.get_bind().execute(sa.text(
        "SELECT 1 FROM owner_briefings WHERE char_length(generated_by) > 40 LIMIT 1"
    )).first()
    if too_long:
        raise RuntimeError("Cannot downgrade: owner_briefings.generated_by contains values longer than 40 characters.")
    op.alter_column(
        "owner_briefings",
        "generated_by",
        existing_type=sa.String(80),
        type_=sa.String(40),
        existing_nullable=False,
        existing_server_default="system",
    )
