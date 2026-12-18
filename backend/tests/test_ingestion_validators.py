from pathlib import Path

import pytest

from app.services.ingestion.parsers import open_parsed_file
from app.services.ingestion.validators import validate_dataset


def validate_csv(tmp_path: Path, name: str, content: str, dataset: str, **kwargs):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8-sig")

    with open_parsed_file(path) as table:
        return validate_dataset(dataset, table, **kwargs)


def test_valid_products_dataset(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name,selling_price,category,cost_price,reorder_level\n"
        "P001,Milk,50.00,Dairy,40.00,10.000\n"
        "P002,Rice,70.00,Grains,55.00,20.000\n",
        "products",
    )

    assert result.can_import is True
    assert result.total_rows == 2
    assert result.valid_rows == 2
    assert result.invalid_rows == 0
    assert result.error_count == 0
    assert result.preview_rows[0]["data"]["selling_price"] == "50.00"


def test_product_header_names_are_normalized(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        " SKU , Product Name , Selling Price \n"
        "P001,Milk,50.00\n",
        "products",
    )

    assert result.can_import is True
    assert result.headers == ("sku", "product_name", "selling_price")


def test_product_optional_defaults_are_applied(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name,selling_price\n"
        "P001,Milk,50.00\n",
        "products",
    )

    data = result.preview_rows[0]["data"]

    assert data["unit"] == "each"
    assert data["category"] is None
    assert data["cost_price"] is None
    assert data["reorder_level"] is None


def test_product_duplicate_sku_is_rejected(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name,selling_price\n"
        "P001,Milk,50.00\n"
        "P001,Full Cream Milk,60.00\n",
        "products",
    )

    assert result.can_import is False
    assert result.valid_rows == 1
    assert result.invalid_rows == 1
    assert any(
        issue.issue_code == "duplicate_row_key"
        for issue in result.issues
    )


def test_product_money_rejects_excess_decimal_places(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name,selling_price\n"
        "P001,Milk,50.123\n",
        "products",
    )

    assert result.can_import is False
    assert result.invalid_rows == 1
    assert any(
        issue.column_name == "selling_price"
        and issue.issue_code == "invalid_decimal"
        for issue in result.issues
    )


def test_product_negative_price_is_rejected(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name,selling_price\n"
        "P001,Milk,-10.00\n",
        "products",
    )

    assert result.can_import is False


def test_missing_required_product_column_invalidates_dataset(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name\n"
        "P001,Milk\n",
        "products",
    )

    assert result.can_import is False
    assert result.invalid_rows == 1
    assert any(
        issue.issue_code == "missing_required_column"
        and issue.column_name == "selling_price"
        for issue in result.issues
    )


def test_unknown_column_creates_warning_without_blocking_valid_rows(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name,selling_price,legacy_note\n"
        "P001,Milk,50.00,old-system-value\n",
        "products",
    )

    assert result.can_import is True
    assert result.warning_count == 1
    assert result.error_count == 0
    assert any(
        issue.issue_code == "unknown_column"
        for issue in result.issues
    )
    assert "legacy_note" not in result.preview_rows[0]["data"]


def test_sales_defaults_and_timezone_are_applied(tmp_path):
    result = validate_csv(
        tmp_path,
        "sales.csv",
        "transaction_id,transaction_date,sku,quantity,unit_price,net_amount\n"
        "T001,2026-12-18T10:30:00,P001,2.500,50.00,125.00\n",
        "sales",
        business_timezone="Asia/Kolkata",
    )

    assert result.can_import is True

    data = result.preview_rows[0]["data"]
    assert data["discount_amount"] == "0"
    assert data["tax_amount"] == "0"
    assert data["transaction_date"].endswith("+05:30")


def test_sales_preserves_explicit_timezone_offset(tmp_path):
    result = validate_csv(
        tmp_path,
        "sales.csv",
        "transaction_id,transaction_date,sku,quantity,unit_price,net_amount\n"
        "T001,2026-12-18T10:30:00+00:00,P001,2,50.00,100.00\n",
        "sales",
        business_timezone="Asia/Kolkata",
    )

    assert result.can_import is True
    assert result.preview_rows[0]["data"]["transaction_date"].endswith("+00:00")


def test_sales_rejects_zero_quantity(tmp_path):
    result = validate_csv(
        tmp_path,
        "sales.csv",
        "transaction_id,transaction_date,sku,quantity,unit_price,net_amount\n"
        "T001,2026-12-18T10:30:00+05:30,P001,0,50.00,0.00\n",
        "sales",
    )

    assert result.can_import is False
    assert any(
        issue.column_name == "quantity"
        for issue in result.issues
    )


def test_inventory_duplicate_sku_and_date_is_rejected(tmp_path):
    result = validate_csv(
        tmp_path,
        "inventory.csv",
        "snapshot_date,sku,quantity_on_hand\n"
        "2026-12-18,P001,20\n"
        "2026-12-18,P001,25\n",
        "inventory",
    )

    assert result.can_import is False
    assert result.valid_rows == 1
    assert result.invalid_rows == 1


def test_inventory_date_must_be_iso_date(tmp_path):
    result = validate_csv(
        tmp_path,
        "inventory.csv",
        "snapshot_date,sku,quantity_on_hand\n"
        "18/12/2026,P001,20\n",
        "inventory",
    )

    assert result.can_import is False


def test_feedback_rating_must_be_between_one_and_five(tmp_path):
    result = validate_csv(
        tmp_path,
        "feedback.csv",
        "feedback_id,submitted_at,rating,review_text\n"
        "F001,2026-12-18T10:00:00+05:30,6,Good service\n",
        "feedback",
    )

    assert result.can_import is False
    assert any(
        issue.column_name == "rating"
        for issue in result.issues
    )


def test_feedback_duplicate_id_is_rejected(tmp_path):
    result = validate_csv(
        tmp_path,
        "feedback.csv",
        "feedback_id,submitted_at,rating,review_text\n"
        "F001,2026-12-18T10:00:00+05:30,5,Excellent\n"
        "F001,2026-12-18T11:00:00+05:30,4,Good\n",
        "feedback",
    )

    assert result.can_import is False
    assert result.valid_rows == 1
    assert result.invalid_rows == 1


def test_feedback_review_text_cannot_be_empty(tmp_path):
    result = validate_csv(
        tmp_path,
        "feedback.csv",
        "feedback_id,submitted_at,rating,review_text\n"
        "F001,2026-12-18T10:00:00+05:30,5,   \n",
        "feedback",
    )

    assert result.can_import is False


def test_duplicate_normalized_headers_are_rejected(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,SKU,product_name,selling_price\n"
        "P001,P002,Milk,50.00\n",
        "products",
    )

    assert result.can_import is False
    assert any(
        issue.issue_code == "duplicate_header"
        for issue in result.issues
    )


def test_empty_dataset_has_validation_error(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name,selling_price\n",
        "products",
    )

    assert result.can_import is False
    assert result.total_rows == 0
    assert any(
        issue.issue_code == "no_data_rows"
        for issue in result.issues
    )


def test_validation_issue_limit_does_not_hide_error_count(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name,selling_price\n"
        "P001,Milk,-1\n"
        "P002,Rice,-2\n"
        "P003,Tea,-3\n",
        "products",
        max_issues=1,
    )

    assert result.error_count == 3
    assert len(result.issues) == 1
    assert result.issues_truncated is True
    assert result.can_import is False


def test_preview_is_limited_to_twenty_rows(tmp_path):
    rows = "".join(
        f"P{i:03d},Product {i},10.00\n"
        for i in range(25)
    )

    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name,selling_price\n" + rows,
        "products",
        preview_limit=100,
    )

    assert result.total_rows == 25
    assert len(result.preview_rows) == 20


def test_invalid_business_timezone_is_rejected(tmp_path):
    path = tmp_path / "products.csv"
    path.write_text(
        "sku,product_name,selling_price\nP001,Milk,50.00\n",
        encoding="utf-8",
    )

    with open_parsed_file(path) as table:
        with pytest.raises(ValueError, match="Invalid business timezone"):
            validate_dataset(
                "products",
                table,
                business_timezone="Not/A_Timezone",
            )


def test_sales_duplicate_exact_line_is_rejected(tmp_path):
    result = validate_csv(
        tmp_path,
        "sales.csv",
        "transaction_id,transaction_date,sku,quantity,unit_price,net_amount\n"
        "T900,2026-12-18T10:00:00+05:30,P001,2.000,50.00,100.00\n"
        "T900,2026-12-18T10:00:00+05:30,P001,2.000,50.00,100.00\n",
        "sales",
    )

    assert result.can_import is False
    assert result.valid_rows == 1
    assert result.invalid_rows == 1
    assert any(
        issue.issue_code == "duplicate_row_key"
        for issue in result.issues
    )


def test_sales_allows_different_products_in_same_transaction(tmp_path):
    result = validate_csv(
        tmp_path,
        "sales.csv",
        "transaction_id,transaction_date,sku,quantity,unit_price,net_amount\n"
        "T901,2026-12-18T10:00:00+05:30,P001,2.000,50.00,100.00\n"
        "T901,2026-12-18T10:00:00+05:30,P002,1.000,70.00,70.00\n",
        "sales",
    )

    assert result.can_import is True
    assert result.valid_rows == 2
    assert result.invalid_rows == 0


def test_product_supplier_lead_time_is_optional(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name,selling_price\n"
        "P001,Milk,50.00\n",
        "products",
    )

    assert result.can_import is True
    assert result.preview_rows[0]["data"]["supplier_lead_time_days"] is None


def test_product_supplier_lead_time_accepts_whole_number(tmp_path):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name,selling_price,supplier_lead_time_days\n"
        "P001,Milk,50.00,7\n",
        "products",
    )

    assert result.can_import is True
    assert result.preview_rows[0]["data"]["supplier_lead_time_days"] == 7


@pytest.mark.parametrize("lead_time", ["-1", "1.5", "3651"])
def test_product_supplier_lead_time_rejects_invalid_values(
    tmp_path,
    lead_time,
):
    result = validate_csv(
        tmp_path,
        "products.csv",
        "sku,product_name,selling_price,supplier_lead_time_days\n"
        f"P001,Milk,50.00,{lead_time}\n",
        "products",
    )

    assert result.can_import is False
    assert any(
        issue.column_name == "supplier_lead_time_days"
        and issue.issue_code == "invalid_integer"
        for issue in result.issues
    )


# M5.4 PRODUCT AVAILABILITY VALIDATION TESTS

def test_availability_accepts_complete_and_partial_observations(tmp_path):
    result = validate_csv(
        tmp_path,
        "availability.csv",
        "availability_date,sku,observed_minutes,available_minutes,"
        "observation_complete,source_note\n"
        "2026-12-16,P001,600,420,true,Monitored POS evidence\n"
        "2026-12-17,P001,240,0,false,Partial monitoring only\n",
        "availability",
        business_timezone="Asia/Kolkata",
    )

    assert result.can_import is True
    assert result.total_rows == 2
    assert result.valid_rows == 2
    assert result.invalid_rows == 0

    complete = result.preview_rows[0]["data"]
    partial = result.preview_rows[1]["data"]

    assert complete["observation_complete"] is True
    assert complete["available_minutes"] == 420
    assert partial["observation_complete"] is False
    assert partial["available_minutes"] == 0


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("true", True),
        ("TRUE", True),
        ("yes", True),
        ("1", True),
        ("false", False),
        ("FALSE", False),
        ("no", False),
        ("0", False),
    ],
)
def test_availability_boolean_values_are_normalized(
    tmp_path,
    raw_value,
    expected,
):
    result = validate_csv(
        tmp_path,
        "availability.csv",
        "availability_date,sku,observed_minutes,available_minutes,"
        "observation_complete\n"
        f"2026-12-17,P001,600,300,{raw_value}\n",
        "availability",
    )

    assert result.can_import is True
    assert result.preview_rows[0]["data"]["observation_complete"] is expected


def test_availability_rejects_available_minutes_above_observed(tmp_path):
    result = validate_csv(
        tmp_path,
        "availability.csv",
        "availability_date,sku,observed_minutes,available_minutes,"
        "observation_complete\n"
        "2026-12-17,P001,300,420,true\n",
        "availability",
    )

    assert result.can_import is False
    assert result.invalid_rows == 1
    assert any(
        issue.issue_code == "availability_exceeds_observed"
        and issue.column_name == "available_minutes"
        for issue in result.issues
    )


@pytest.mark.parametrize(
    ("observed", "available", "expected_column"),
    [
        ("0", "0", "observed_minutes"),
        ("1441", "100", "observed_minutes"),
        ("60.5", "30", "observed_minutes"),
        ("600", "-1", "available_minutes"),
        ("600", "601", "available_minutes"),
        ("600", "30.5", "available_minutes"),
    ],
)
def test_availability_rejects_invalid_minute_values(
    tmp_path,
    observed,
    available,
    expected_column,
):
    result = validate_csv(
        tmp_path,
        "availability.csv",
        "availability_date,sku,observed_minutes,available_minutes,"
        "observation_complete\n"
        f"2026-12-17,P001,{observed},{available},true\n",
        "availability",
    )

    assert result.can_import is False
    assert any(
        issue.column_name == expected_column
        for issue in result.issues
    )


def test_availability_rejects_invalid_boolean(tmp_path):
    result = validate_csv(
        tmp_path,
        "availability.csv",
        "availability_date,sku,observed_minutes,available_minutes,"
        "observation_complete\n"
        "2026-12-17,P001,600,300,maybe\n",
        "availability",
    )

    assert result.can_import is False
    assert any(
        issue.column_name == "observation_complete"
        and issue.issue_code == "invalid_boolean"
        for issue in result.issues
    )


def test_availability_rejects_duplicate_sku_date_in_file(tmp_path):
    result = validate_csv(
        tmp_path,
        "availability.csv",
        "availability_date,sku,observed_minutes,available_minutes,"
        "observation_complete\n"
        "2026-12-16,P001,600,500,true\n"
        "2026-12-16,P001,600,300,true\n",
        "availability",
    )

    assert result.can_import is False
    assert result.valid_rows == 1
    assert result.invalid_rows == 1
    assert any(
        issue.issue_code == "duplicate_row_key"
        for issue in result.issues
    )


def test_availability_allows_different_skus_on_same_date(tmp_path):
    result = validate_csv(
        tmp_path,
        "availability.csv",
        "availability_date,sku,observed_minutes,available_minutes,"
        "observation_complete\n"
        "2026-12-16,P001,600,500,true\n"
        "2026-12-16,P002,600,400,true\n",
        "availability",
    )

    assert result.can_import is True
    assert result.valid_rows == 2


def test_availability_rejects_future_business_date(tmp_path):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    tomorrow = (
        datetime.now(ZoneInfo("Asia/Kolkata")).date()
        + timedelta(days=1)
    ).isoformat()

    result = validate_csv(
        tmp_path,
        "availability.csv",
        "availability_date,sku,observed_minutes,available_minutes,"
        "observation_complete\n"
        f"{tomorrow},P001,600,500,true\n",
        "availability",
        business_timezone="Asia/Kolkata",
    )

    assert result.can_import is False
    assert any(
        issue.issue_code == "future_availability_date"
        for issue in result.issues
    )


def test_availability_requires_all_evidence_columns(tmp_path):
    result = validate_csv(
        tmp_path,
        "availability.csv",
        "availability_date,sku,observed_minutes,available_minutes\n"
        "2026-12-17,P001,600,500\n",
        "availability",
    )

    assert result.can_import is False
    assert any(
        issue.issue_code == "missing_required_column"
        and issue.column_name == "observation_complete"
        for issue in result.issues
    )
