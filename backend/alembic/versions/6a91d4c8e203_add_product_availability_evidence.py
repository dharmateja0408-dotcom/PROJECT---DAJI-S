"""add product availability evidence

Revision ID: 6a91d4c8e203
Revises: 0bdf4c2e897b
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "6a91d4c8e203"
down_revision: Union[str, Sequence[str], None] = "0bdf4c2e897b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "product_availability",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("import_batch_id", sa.UUID(), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("availability_date", sa.Date(), nullable=False),
        sa.Column("sku", sa.String(length=100), nullable=False),
        sa.Column("observed_minutes", sa.Integer(), nullable=False),
        sa.Column("available_minutes", sa.Integer(), nullable=False),
        sa.Column("observation_complete", sa.Boolean(), nullable=False),
        sa.Column("source_note", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source_row_number >= 2",
            name="ck_product_availability_source_row_number",
        ),
        sa.CheckConstraint(
            "observed_minutes BETWEEN 1 AND 1440",
            name="ck_product_availability_observed_minutes",
        ),
        sa.CheckConstraint(
            "available_minutes >= 0 AND available_minutes <= observed_minutes",
            name="ck_product_availability_available_minutes",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "import_batch_id"],
            ["import_batches.business_id", "import_batches.id"],
            ondelete="CASCADE",
            name="fk_product_availability_business_batch",
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "sku"],
            ["products.business_id", "products.sku"],
            name="fk_product_availability_business_product_sku",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "business_id",
            "sku",
            "availability_date",
            name="uq_product_availability_business_sku_date",
        ),
        sa.UniqueConstraint(
            "import_batch_id",
            "source_row_number",
            name="uq_product_availability_batch_source_row",
        ),
    )

    op.create_index(
        "ix_product_availability_business_date",
        "product_availability",
        ["business_id", "availability_date"],
        unique=False,
    )

    op.drop_constraint(
        "ck_import_batches_dataset_type",
        "import_batches",
        type_="check",
    )
    op.create_check_constraint(
        "ck_import_batches_dataset_type",
        "import_batches",
        "dataset_type IN "
        "('products', 'sales', 'inventory', 'feedback', 'availability')",
    )


def downgrade() -> None:
    # Protect imported availability data. The previous dataset-type
    # constraint cannot be restored while availability batches exist.
    bind = op.get_bind()
    availability_batch_count = bind.scalar(
        sa.text(
            "SELECT COUNT(*) FROM import_batches "
            "WHERE dataset_type = :dataset_type"
        ),
        {"dataset_type": "availability"},
    )

    if availability_batch_count:
        raise RuntimeError(
            "Cannot downgrade product availability migration: "
            f"found {availability_batch_count} availability import batch(es). "
            "Export the required data and explicitly remove the availability "
            "batches and related evidence before retrying the downgrade. "
            "No schema changes were made."
        )

    op.drop_constraint(
        "ck_import_batches_dataset_type",
        "import_batches",
        type_="check",
    )
    op.create_check_constraint(
        "ck_import_batches_dataset_type",
        "import_batches",
        "dataset_type IN ('products', 'sales', 'inventory', 'feedback')",
    )

    op.drop_index(
        "ix_product_availability_business_date",
        table_name="product_availability",
    )
    op.drop_table("product_availability")
