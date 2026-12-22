from conftest import register_verified
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.models import (
    Business,
    BusinessMembership,
    ImportBatch,
    InventorySnapshot,
    Product,
    SalesCoverageDeclaration,
    SalesLineItem,
    User,
)
from app.db.session import SessionLocal
from app.main import app
from app.services.advanced_forecasting import run_model_selection_forecast


client = TestClient(app)
ZONE = ZoneInfo("Asia/Kolkata")


def test_rolled_forecast_discloses_uncalibrated_period_bands():
    from datetime import date

    start = date(2026, 1, 1)
    dates = [start + timedelta(days=i) for i in range(60)]
    result = run_model_selection_forecast(
        [float(100 + i % 7) for i in range(60)], dates, horizon_days=14, granularity="weekly",
    )
    assert result["status"] == "ok"
    assert any("not calibrated prediction intervals for the period total" in note for note in result["limitations"])
    assert len(result["forecast"]) == 2


@pytest.fixture
def forecast_context():
    user_ids = []
    business_ids = []

    def create_user():
        email = f"forecast-{uuid.uuid4().hex}@example.com"
        password = "SecurePassword123!"

        registration = register_verified(client,
            "/api/v1/auth/register",
            json={
                "email": email,
                "full_name": "Forecast Test User",
                "password": password,
            },
        )
        assert registration.status_code == 201

        user_id = registration.json()["id"]
        user_ids.append(user_id)

        login = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200

        return {
            "Authorization": f"Bearer {login.json()['access_token']}"
        }

    def create_business(headers):
        response = client.post(
            "/api/v1/businesses/",
            headers=headers,
            json={
                "name": f"Forecast Store {uuid.uuid4().hex[:8]}",
                "business_type": "supermarket",
                "timezone": "Asia/Kolkata",
            },
        )
        assert response.status_code == 201

        business = response.json()
        business_ids.append(business["id"])
        return business

    yield {
        "create_user": create_user,
        "create_business": create_business,
    }

    with SessionLocal() as db:
        ids = [uuid.UUID(value) for value in business_ids]

        if ids:
            for model in (
                SalesLineItem,
                InventorySnapshot,
                SalesCoverageDeclaration,
                Product,
                ImportBatch,
                BusinessMembership,
            ):
                db.execute(
                    delete(model).where(model.business_id.in_(ids))
                )

            db.execute(delete(Business).where(Business.id.in_(ids)))

        if user_ids:
            db.execute(
                delete(User).where(
                    User.id.in_([uuid.UUID(value) for value in user_ids])
                )
            )

        db.commit()


def history_dates(lookback_days=28):
    today = datetime.now(ZONE).date()
    period_end = today - timedelta(days=1)
    period_start = period_end - timedelta(days=lookback_days - 1)
    return period_start, period_end


def seed_forecast_history(business_id):
    business_uuid = uuid.UUID(business_id)
    start, end = history_dates(28)

    with SessionLocal() as db:
        batches = {}

        for dataset in ("products", "sales", "inventory"):
            batch = ImportBatch(
                business_id=business_uuid,
                dataset_type=dataset,
                original_filename=f"forecast-{dataset}.csv",
                storage_key=f"{uuid.uuid4().hex}.csv",
                file_size_bytes=1,
                file_sha256=sha256(uuid.uuid4().bytes).hexdigest(),
                status="imported",
                total_rows=28 if dataset == "sales" else 1,
                valid_rows=28 if dataset == "sales" else 1,
            )
            db.add(batch)
            db.flush()
            batches[dataset] = batch

        db.add(
            Product(
                business_id=business_uuid,
                import_batch_id=batches["products"].id,
                source_row_number=2,
                sku="FORECAST-001",
                product_name="Forecast Rice",
                category="Grocery",
                unit="kg",
                selling_price=Decimal("10.00"),
                cost_price=Decimal("7.00"),
                reorder_level=Decimal("10.000"),
                supplier_lead_time_days=7,
            )
        )
        db.flush()

        # Repeat a seven-day demand pattern four times.
        for index in range(28):
            day = start + timedelta(days=index)
            quantity = Decimal(str(index % 7 + 1))

            db.add(
                SalesLineItem(
                    business_id=business_uuid,
                    import_batch_id=batches["sales"].id,
                    source_row_number=index + 2,
                    transaction_id=f"FORECAST-TXN-{index + 1}",
                    transaction_date=datetime.combine(
                        day,
                        time(12, 0),
                        tzinfo=ZONE,
                    ),
                    sku="FORECAST-001",
                    quantity=quantity,
                    unit_price=Decimal("10.00"),
                    discount_amount=Decimal("0.00"),
                    tax_amount=Decimal("0.00"),
                    net_amount=quantity * Decimal("10.00"),
                )
            )

        db.add(
            InventorySnapshot(
                business_id=business_uuid,
                import_batch_id=batches["inventory"].id,
                source_row_number=2,
                snapshot_date=end,
                sku="FORECAST-001",
                quantity_on_hand=Decimal("100.000"),
                reorder_level=Decimal("10.000"),
                unit_cost=Decimal("7.00"),
            )
        )

        db.commit()

    return start, end


def declare_complete_coverage(business_id, headers, start, end):
    return client.post(
        f"/api/v1/businesses/{business_id}/sales/coverage",
        headers=headers,
        json={
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "declaration_note": "Complete POS history for forecast test",
        },
    )


def forecast_request(
    business_id,
    headers,
    lookback_days=28,
    horizon_days=7,
):
    return client.get(
        f"/api/v1/businesses/{business_id}/predictive/forecast",
        headers=headers,
        params={
            "lookback_days": lookback_days,
            "horizon_days": horizon_days,
        },
    )


def test_complete_coverage_produces_revenue_and_product_forecasts(
    forecast_context,
):
    headers = forecast_context["create_user"]()
    business = forecast_context["create_business"](headers)

    start, end = seed_forecast_history(business["id"])

    declaration = declare_complete_coverage(
        business["id"], headers, start, end
    )
    assert declaration.status_code == 201, declaration.text

    response = forecast_request(business["id"], headers)

    assert response.status_code == 200, response.text
    data = response.json()

    assert data["forecast_status"] == "ready"
    assert data["readiness"]["sales_coverage"]["is_complete"] is True

    revenue = data["revenue_forecast"]
    assert revenue is not None
    assert revenue["metric"] == "daily_revenue"
    assert revenue["model_name"] == "seasonal_naive_7"
    assert revenue["history_days"] == 28
    assert revenue["backtest_days"] == 7
    assert Decimal(revenue["backtest_mae"]) == Decimal("0")
    assert len(revenue["forecast_points"]) == 7

    product_forecasts = data["observed_sales_forecasts"]
    assert len(product_forecasts) == 1

    product = product_forecasts[0]
    assert product["sku"] == "FORECAST-001"
    assert product["forecast"]["metric"] == "daily_observed_units"
    assert product["forecast"]["model_name"] == "seasonal_naive_7"
    assert len(product["forecast"]["forecast_points"]) == 7

    # The forecast points must begin after the last historical date.
    first_date = end + timedelta(days=1)
    assert revenue["forecast_points"][0]["forecast_date"] == (
        first_date.isoformat()
    )


def test_incomplete_coverage_returns_no_forecast(
    forecast_context,
):
    headers = forecast_context["create_user"]()
    business = forecast_context["create_business"](headers)

    seed_forecast_history(business["id"])

    response = forecast_request(business["id"], headers)

    assert response.status_code == 200
    data = response.json()

    assert data["forecast_status"] == "insufficient_data"
    assert data["revenue_forecast"] is None
    assert data["observed_sales_forecasts"] == []
    assert data["readiness"]["sales_coverage"]["is_complete"] is False


def test_revoked_coverage_returns_no_forecast(
    forecast_context,
):
    headers = forecast_context["create_user"]()
    business = forecast_context["create_business"](headers)

    start, end = seed_forecast_history(business["id"])

    declaration = declare_complete_coverage(
        business["id"], headers, start, end
    )
    assert declaration.status_code == 201

    revoke = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage/"
        f"{declaration.json()['id']}/revoke",
        headers=headers,
        json={"reason": "Source file was later found incomplete"},
    )
    assert revoke.status_code == 200

    response = forecast_request(business["id"], headers)

    assert response.status_code == 200
    data = response.json()

    assert data["forecast_status"] == "insufficient_data"
    assert data["revenue_forecast"] is None


def test_non_member_cannot_access_predictive_forecast(
    forecast_context,
):
    owner_headers = forecast_context["create_user"]()
    business = forecast_context["create_business"](owner_headers)

    outsider_headers = forecast_context["create_user"]()

    response = forecast_request(
        business["id"], outsider_headers
    )

    assert response.status_code == 404


def test_invalid_forecast_horizon_is_rejected(
    forecast_context,
):
    headers = forecast_context["create_user"]()
    business = forecast_context["create_business"](headers)

    response = forecast_request(
        business["id"],
        headers,
        horizon_days=29,
    )

    assert response.status_code == 422
