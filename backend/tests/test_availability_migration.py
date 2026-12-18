import importlib.util
from pathlib import Path
from unittest.mock import Mock, call

import pytest
from sqlalchemy import create_engine, text


MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "6a91d4c8e203_add_product_availability_evidence.py"
)


def load_migration():
    spec = importlib.util.spec_from_file_location(
        "availability_migration_under_test",
        MIGRATION_PATH,
    )
    assert spec is not None
    assert spec.loader is not None

    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


@pytest.fixture
def connection():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE import_batches (
                    id INTEGER PRIMARY KEY,
                    dataset_type VARCHAR NOT NULL
                )
                """
            )
        )

    with engine.connect() as conn:
        yield conn

    engine.dispose()


def test_downgrade_blocks_when_availability_batches_exist(
    connection, monkeypatch
):
    connection.execute(
        text(
            """
            INSERT INTO import_batches (dataset_type)
            VALUES ('availability')
            """
        )
    )
    connection.commit()

    migration = load_migration()
    mock_op = Mock()
    mock_op.get_bind.return_value = connection
    monkeypatch.setattr(migration, "op", mock_op)

    with pytest.raises(
        RuntimeError,
        match="found 1 availability import batch",
    ):
        migration.downgrade()

    # The guard must run before any schema operation.
    assert mock_op.method_calls == [call.get_bind()]

    remaining = connection.scalar(
        text(
            "SELECT COUNT(*) FROM import_batches "
            "WHERE dataset_type = 'availability'"
        )
    )
    assert remaining == 1


def test_downgrade_continues_when_no_availability_batches_exist(
    connection, monkeypatch
):
    migration = load_migration()
    mock_op = Mock()
    mock_op.get_bind.return_value = connection
    monkeypatch.setattr(migration, "op", mock_op)

    migration.downgrade()

    assert mock_op.method_calls == [
        call.get_bind(),
        call.drop_constraint(
            "ck_import_batches_dataset_type",
            "import_batches",
            type_="check",
        ),
        call.create_check_constraint(
            "ck_import_batches_dataset_type",
            "import_batches",
            "dataset_type IN "
            "('products', 'sales', 'inventory', 'feedback')",
        ),
        call.drop_index(
            "ix_product_availability_business_date",
            table_name="product_availability",
        ),
        call.drop_table("product_availability"),
    ]
