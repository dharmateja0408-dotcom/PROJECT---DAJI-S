import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.models import Business, BusinessMembership, ImportBatch, Product
from app.db.session import SessionLocal
from app.main import app
from test_decision_context_api import decision_api_context

client = TestClient(app)


def market_url(business_id, resource):
    return f"/api/v1/businesses/{business_id}/market/{resource}"


def create_local_product(business_id, user_id, sku="LOCAL-COFFEE-250"):
    with SessionLocal() as db:
        batch = ImportBatch(
            business_id=uuid.UUID(str(business_id)),
            uploaded_by_user_id=uuid.UUID(str(user_id)),
            dataset_type="products",
            original_filename="market-test-products.csv",
            storage_key=f"market-tests/{uuid.uuid4().hex}.csv",
            file_size_bytes=1,
            file_sha256=uuid.uuid4().hex + uuid.uuid4().hex[:32],
            status="imported",
            total_rows=1,
            valid_rows=1,
            invalid_rows=0,
        )
        db.add(batch)
        db.flush()
        product = Product(
            business_id=uuid.UUID(str(business_id)),
            import_batch_id=batch.id,
            source_row_number=2,
            sku=sku,
            product_name="Local Ground Coffee 250 g",
            category="Beverages",
            unit="pack",
            selling_price=Decimal("199.00"),
            cost_price=Decimal("130.00"),
        )
        db.add(product)
        db.commit()
    return sku


def setup_market_records(context):
    business = context["business"]
    owner = context["members"]["owner"]
    headers = owner["headers"]
    competitor_response = client.post(
        market_url(business["id"], "competitors"),
        headers=headers,
        json={"name": "Neighbourhood Mart", "city": "Hyderabad", "country_code": "IN"},
    )
    assert competitor_response.status_code == 201, competitor_response.text
    competitor = competitor_response.json()
    source_response = client.post(
        market_url(business["id"], "sources"),
        headers=headers,
        json={"name": "Manual Store Visit", "source_type": "manual", "notes": "Recorded by store team"},
    )
    assert source_response.status_code == 201, source_response.text
    source = source_response.json()
    sku = create_local_product(business["id"], owner["id"])
    mapping_response = client.post(
        market_url(business["id"], "mappings"),
        headers=headers,
        json={
            "competitor_id": competitor["id"],
            "local_sku": sku,
            "competitor_sku": "NM-COFFEE-250",
            "competitor_product_name": "Neighbourhood Arabica Coffee 250 g",
            "match_method": "manual",
        },
    )
    assert mapping_response.status_code == 201, mapping_response.text
    return competitor, source, mapping_response.json()


def test_market_competitor_registry_and_duplicate_normalization(decision_api_context):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    url = market_url(business["id"], "competitors")
    created = client.post(url, headers=owner["headers"], json={"name": "  City Fresh   Stores ", "website_url": "https://example.com", "city": "Hyderabad"})
    assert created.status_code == 201, created.text
    assert created.json()["name"] == "City Fresh Stores"
    duplicate = client.post(url, headers=owner["headers"], json={"name": "city fresh stores"})
    assert duplicate.status_code == 409
    listed = client.get(url, headers=decision_api_context["members"]["viewer"]["headers"])
    assert listed.status_code == 200
    assert len(listed.json()) == 1


def test_source_registry_is_owner_manager_write_and_member_read(decision_api_context):
    business = decision_api_context["business"]
    members = decision_api_context["members"]
    url = market_url(business["id"], "sources")
    denied = client.post(url, headers=members["analyst"]["headers"], json={"name": "Public Source", "source_type": "public_api"})
    assert denied.status_code == 403
    created = client.post(url, headers=members["manager"]["headers"], json={"name": "Official Price Feed", "source_type": "public_api", "source_url": "https://example.com/prices", "terms_url": "https://example.com/terms", "attribution_text": "Example provider"})
    assert created.status_code == 201, created.text
    assert created.json()["source_type"] == "public_api"
    read = client.get(url, headers=members["viewer"]["headers"])
    assert read.status_code == 200
    assert read.json()[0]["name"] == "Official Price Feed"


def test_mapping_requires_competitor_and_local_product_in_same_business(decision_api_context):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    competitor_response = client.post(market_url(business["id"], "competitors"), headers=owner["headers"], json={"name": "Value Basket"})
    assert competitor_response.status_code == 201
    url = market_url(business["id"], "mappings")
    invalid = client.post(url, headers=owner["headers"], json={"competitor_id": competitor_response.json()["id"], "local_sku": "NOT-IN-CATALOG", "competitor_sku": "VB-1", "competitor_product_name": "Beans"})
    assert invalid.status_code == 404
    sku = create_local_product(business["id"], owner["id"])
    valid = client.post(url, headers=owner["headers"], json={"competitor_id": competitor_response.json()["id"], "local_sku": sku, "competitor_sku": "VB-COFFEE-1", "competitor_product_name": "Value Basket Coffee"})
    assert valid.status_code == 201, valid.text
    assert valid.json()["local_sku"] == sku


def test_market_observation_provenance_verification_and_immutability(decision_api_context):
    business = decision_api_context["business"]
    members = decision_api_context["members"]
    competitor, source, mapping = setup_market_records(decision_api_context)
    url = market_url(business["id"], "observations")
    payload = {
        "mapping_id": mapping["id"],
        "source_id": source["id"],
        "observed_at": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
        "observed_price": "179.00",
        "currency_code": "INR",
        "price_unit": "250 g pack",
        "source_reference_url": "https://example.com/product/coffee",
        "notes": "Shelf label photographed during store visit",
    }
    created = client.post(url, headers=members["analyst"]["headers"], json=payload)
    assert created.status_code == 201, created.text
    observation = created.json()
    assert observation["competitor_id"] == competitor["id"]
    assert observation["verification_status"] == "unverified"
    assert observation["source_id"] == source["id"]
    assert observation["captured_at"]

    viewer_list = client.get(url, headers=members["viewer"]["headers"], params={"verification_status": "unverified"})
    assert viewer_list.status_code == 200
    assert len(viewer_list.json()) == 1

    verify_url = f"{url}/{observation['id']}/verification"
    analyst_verify = client.post(verify_url, headers=members["analyst"]["headers"], json={"status": "verified"})
    assert analyst_verify.status_code == 403
    verified = client.post(verify_url, headers=members["manager"]["headers"], json={"status": "verified", "note": "Checked against the recorded shelf label"})
    assert verified.status_code == 200, verified.text
    assert verified.json()["verification_status"] == "verified"
    assert verified.json()["verified_by_user_id"] == members["manager"]["id"]
    assert verified.json()["verified_at"]

    repeated = client.post(verify_url, headers=members["owner"]["headers"], json={"status": "rejected", "note": "Changed my mind"})
    assert repeated.status_code == 409
    assert client.patch(verify_url, headers=members["owner"]["headers"], json={"status": "rejected", "note": "x"}).status_code == 405
    assert client.delete(f"{url}/{observation['id']}", headers=members["owner"]["headers"]).status_code == 404


def test_rejected_observation_requires_reason(decision_api_context):
    business = decision_api_context["business"]
    members = decision_api_context["members"]
    _, source, mapping = setup_market_records(decision_api_context)
    url = market_url(business["id"], "observations")
    created = client.post(url, headers=members["analyst"]["headers"], json={
        "mapping_id": mapping["id"], "source_id": source["id"],
        "observed_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
        "observed_price": "145.00", "price_unit": "pack",
    })
    assert created.status_code == 201, created.text
    verify_url = f"{url}/{created.json()['id']}/verification"
    no_note = client.post(verify_url, headers=members["owner"]["headers"], json={"status": "rejected"})
    assert no_note.status_code == 422
    rejected = client.post(verify_url, headers=members["owner"]["headers"], json={"status": "rejected", "note": "Could not confirm the shelf price"})
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["verification_status"] == "rejected"


@pytest.mark.parametrize("payload", [
    {"mapping_id": str(uuid.uuid4()), "source_id": str(uuid.uuid4()), "observed_at": datetime.now(timezone.utc).isoformat(), "observed_price": "0", "price_unit": "each"},
    {"mapping_id": str(uuid.uuid4()), "source_id": str(uuid.uuid4()), "observed_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(), "observed_price": "12.00", "price_unit": "each"},
    {"mapping_id": str(uuid.uuid4()), "source_id": str(uuid.uuid4()), "observed_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(), "observed_price": "12.00", "price_unit": "each"},
    {"mapping_id": str(uuid.uuid4()), "source_id": str(uuid.uuid4()), "observed_at": datetime.now(timezone.utc).isoformat(), "observed_price": "12.00", "currency_code": "rupee", "price_unit": "each"},
])
def test_market_observation_rejects_invalid_market_facts(decision_api_context, payload):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    response = client.post(market_url(business["id"], "observations"), headers=owner["headers"], json=payload)
    assert response.status_code == 422


def test_non_member_and_unauthenticated_users_cannot_read_market_data(decision_api_context):
    business = decision_api_context["business"]
    url = market_url(business["id"], "competitors")
    outsider = client.get(url, headers=decision_api_context["outsider"]["headers"])
    assert outsider.status_code == 404
    unauthenticated = client.get(url)
    assert unauthenticated.status_code == 401


def test_market_records_are_tenant_scoped(decision_api_context):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    competitor = client.post(market_url(business["id"], "competitors"), headers=owner["headers"], json={"name": "Only This Store"})
    assert competitor.status_code == 201
    # The other tenant cannot be reached through a different business ID without membership.
    outsider = decision_api_context["outsider"]
    response = client.get(market_url(business["id"], "competitors"), headers=outsider["headers"])
    assert response.status_code == 404


def test_member_of_another_business_cannot_access_market_records(decision_api_context):
    original_business = decision_api_context["business"]
    other_user = decision_api_context["outsider"]

    # This user owns a different business, but has no membership in the original.
    created = client.post(
        "/api/v1/businesses/",
        headers=other_user["headers"],
        json={
            "name": f"Other Tenant {uuid.uuid4().hex[:8]}",
            "business_type": "supermarket",
            "timezone": "Asia/Kolkata",
        },
    )
    assert created.status_code == 201, created.text
    other_business_id = created.json()["id"]

    try:
        own_business_read = client.get(
            market_url(other_business_id, "competitors"),
            headers=other_user["headers"],
        )
        assert own_business_read.status_code == 200

        cross_business_read = client.get(
            market_url(original_business["id"], "competitors"),
            headers=other_user["headers"],
        )
        assert cross_business_read.status_code == 404
    finally:
        with SessionLocal() as db:
            other_business_uuid = uuid.UUID(other_business_id)
            db.execute(
                delete(BusinessMembership).where(
                    BusinessMembership.business_id == other_business_uuid
                )
            )
            db.execute(
                delete(Business).where(Business.id == other_business_uuid)
            )
            db.commit()
