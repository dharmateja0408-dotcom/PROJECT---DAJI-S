"""Shared request rate limit events."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "f4c8a2d9b601"
down_revision = "e3a8b6d2f1c7"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("rate_limit_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("bucket", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_rate_limit_bucket_created", "rate_limit_events", ["bucket", "created_at"])
    op.create_index("ix_rate_limit_created", "rate_limit_events", ["created_at"])


def downgrade():
    op.drop_table("rate_limit_events")
