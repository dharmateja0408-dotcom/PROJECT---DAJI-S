"""Track accounts awaiting email verification without changing existing accounts."""
from alembic import op
import sqlalchemy as sa

revision = "e3a8b6d2f1c7"
down_revision = "d2f7a1c9e4b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("pending_email_verification", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    if op.get_bind().execute(sa.text(
        "SELECT 1 FROM users WHERE pending_email_verification = true LIMIT 1"
    )).first():
        raise RuntimeError("Cannot downgrade while accounts await email verification.")
    op.drop_column("users", "pending_email_verification")
