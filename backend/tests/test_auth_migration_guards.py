import importlib.util
from pathlib import Path
from unittest.mock import Mock, call

import pytest
from sqlalchemy import create_engine, text


VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load_migration(filename: str, module_name: str):
    spec = importlib.util.spec_from_file_location(
        module_name, VERSIONS / filename
    )
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


@pytest.fixture
def connection():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE users (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                email_verified_at TEXT
            )
        """))
        conn.execute(text("""
            CREATE TABLE auth_email_tokens (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                purpose TEXT NOT NULL,
                token_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                used_at TEXT,
                failed_attempts INTEGER NOT NULL DEFAULT 0
            )
        """))

    with engine.connect() as conn:
        yield conn

    engine.dispose()


def insert_user(connection, *, created_at="2000-01-01 00:00:00",
                email_verified_at="2000-01-01 00:00:00"):
    connection.execute(text("""
        INSERT INTO users (id, created_at, email_verified_at)
        VALUES ('user-1', :created_at, :verified_at)
    """), {"created_at": created_at, "verified_at": email_verified_at})
    connection.commit()


def insert_token(connection, *, purpose="verify", expires_at="9999-01-01 00:00:00",
                 used_at=None, failed_attempts=0):
    connection.execute(text("""
        INSERT INTO auth_email_tokens
        (id, user_id, purpose, token_hash, created_at, expires_at, used_at, failed_attempts)
        VALUES ('token-1', 'user-1', :purpose, 'digest', '2000-01-01 00:00:00',
                :expires_at, :used_at, :attempts)
    """), {
        "purpose": purpose,
        "expires_at": expires_at,
        "used_at": used_at,
        "attempts": failed_attempts,
    })
    connection.commit()


def mock_alembic(migration, connection, monkeypatch):
    mock_op = Mock()
    mock_op.get_bind.return_value = connection
    monkeypatch.setattr(migration, "op", mock_op)
    return mock_op


def test_email_ownership_downgrade_blocks_active_tokens(connection, monkeypatch):
    insert_user(connection)
    insert_token(connection, purpose="reset")

    migration = load_migration(
        "c9e2a4f6b8d0_auth_email_ownership.py",
        "email_ownership_active_token_test",
    )
    mock_op = mock_alembic(migration, connection, monkeypatch)

    with pytest.raises(RuntimeError, match="active email token"):
        migration.downgrade()

    assert mock_op.method_calls == [call.get_bind()]
    assert connection.scalar(text("SELECT COUNT(*) FROM auth_email_tokens")) == 1


def test_email_ownership_downgrade_preserves_post_backfill_verification(
    connection, monkeypatch
):
    insert_user(
        connection,
        created_at="2000-01-01 00:00:00",
        email_verified_at="2001-01-01 00:00:00",
    )

    migration = load_migration(
        "c9e2a4f6b8d0_auth_email_ownership.py",
        "email_ownership_verification_test",
    )
    mock_op = mock_alembic(migration, connection, monkeypatch)

    with pytest.raises(RuntimeError, match="verification evidence"):
        migration.downgrade()

    assert mock_op.method_calls == [call.get_bind()]


def test_email_ownership_downgrade_allows_backfilled_accounts_and_inactive_tokens(
    connection, monkeypatch
):
    insert_user(connection)
    insert_token(
        connection,
        purpose="verify",
        expires_at="2001-01-01 00:00:00",
    )

    migration = load_migration(
        "c9e2a4f6b8d0_auth_email_ownership.py",
        "email_ownership_safe_downgrade_test",
    )
    mock_op = mock_alembic(migration, connection, monkeypatch)

    migration.downgrade()

    assert mock_op.method_calls == [
        call.get_bind(),
        call.drop_table("auth_email_tokens"),
        call.drop_column("users", "email_verified_at"),
    ]


def test_otp_attempt_downgrade_blocks_active_failed_otp(connection, monkeypatch):
    insert_user(connection)
    insert_token(
        connection,
        purpose="verify_otp",
        failed_attempts=3,
    )

    migration = load_migration(
        "d2f7a1c9e4b6_email_otp_attempts.py",
        "otp_attempt_active_lock_test",
    )
    mock_op = mock_alembic(migration, connection, monkeypatch)

    with pytest.raises(RuntimeError, match="active OTP"):
        migration.downgrade()

    assert mock_op.method_calls == [call.get_bind()]


def test_otp_attempt_downgrade_allows_expired_or_consumed_codes(
    connection, monkeypatch
):
    insert_user(connection)
    insert_token(
        connection,
        purpose="verify_otp",
        expires_at="2001-01-01 00:00:00",
        failed_attempts=3,
    )

    migration = load_migration(
        "d2f7a1c9e4b6_email_otp_attempts.py",
        "otp_attempt_safe_downgrade_test",
    )
    mock_op = mock_alembic(migration, connection, monkeypatch)

    migration.downgrade()

    assert mock_op.method_calls == [
        call.get_bind(),
        call.drop_column("auth_email_tokens", "failed_attempts"),
    ]
