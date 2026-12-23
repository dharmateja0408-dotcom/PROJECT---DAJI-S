"""Add email ownership and recovery tokens, preserving existing accounts."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c9e2a4f6b8d0"
down_revision = "b8d1f3e5a7c9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))
    # Existing accounts retain access. Only subsequent registrations require proof.
    op.execute("UPDATE users SET email_verified_at = created_at")
    op.create_table(
        "auth_email_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purpose", sa.String(20), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "purpose"),
    )


def downgrade() -> None:
    bind = op.get_bind()

    active_tokens = bind.scalar(sa.text(
        "SELECT COUNT(*) FROM auth_email_tokens "
        "WHERE used_at IS NULL AND expires_at > CURRENT_TIMESTAMP"
    ))
    if active_tokens:
        raise RuntimeError(
            "Cannot downgrade email ownership migration: "
            f"found {active_tokens} active email token(s). "
            "Consume or allow them to expire before retrying. "
            "No schema changes were made."
        )

    verified_accounts = bind.scalar(sa.text(
        "SELECT COUNT(*) FROM users "
        "WHERE email_verified_at IS NOT NULL "
        "AND email_verified_at <> created_at"
    ))
    if verified_accounts:
        raise RuntimeError(
            "Cannot downgrade email ownership migration: "
            f"found {verified_accounts} account(s) with verification "
            "evidence created after the migration backfill. "
            "Export and preserve this evidence before retrying. "
            "No schema changes were made."
        )

    op.drop_table("auth_email_tokens")
    op.drop_column("users", "email_verified_at")
