"""Track failed registration code attempts."""
from alembic import op
import sqlalchemy as sa

revision = "d2f7a1c9e4b6"
down_revision = "c9e2a4f6b8d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("auth_email_tokens", sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    bind = op.get_bind()
    locked_otps = bind.scalar(sa.text(
        "SELECT COUNT(*) FROM auth_email_tokens "
        "WHERE purpose = 'verify_otp' "
        "AND failed_attempts > 0 "
        "AND used_at IS NULL "
        "AND expires_at > CURRENT_TIMESTAMP"
    ))
    if locked_otps:
        raise RuntimeError(
            "Cannot downgrade OTP-attempt migration: "
            f"found {locked_otps} active OTP(s) with failed attempts. "
            "Allow them to expire or be consumed before retrying. "
            "No schema changes were made."
        )

    op.drop_column("auth_email_tokens", "failed_attempts")
