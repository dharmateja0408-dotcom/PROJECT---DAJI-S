from conftest import register_verified
"""Comprehensive end-to-end PostgreSQL + FastAPI verification for DAJIS 2.0."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
import json
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete
from app.core.config import settings

from app.db.models import (
    Business,
    BusinessMembership,
    ImportBatch,
    InventorySnapshot,
    Product,
    SalesLineItem,
    SalesCoverageDeclaration,
    Store,
    User,
)
from app.db.session import SessionLocal
from app.main import app


client = TestClient(app)


def _register_and_login(email: str, password: str = "StrongPass!2026", full_name: str = "Test User") -> dict:
    r = register_verified(client,"/api/v1/auth/register", json={"email": email, "password": password, "full_name": full_name})
    assert r.status_code in (200, 201), r.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return {"headers": {"Authorization": f"Bearer {token}"}, "user_id": r.json()["id"]}


def _seed_supermarket_data(business_id: uuid.UUID) -> list[str]:
    """Seed 35 days of realistic supermarket products, inventory, and sales."""
    now = datetime.now(timezone.utc)
    today = now.date()
    skus = ["RICE-5KG", "MILK-1L", "OIL-1L", "SUGAR-1KG"]
    specs = [
        ("RICE-5KG", "Basmati Rice 5kg", "Grains", Decimal("520.00"), Decimal("410.00"), Decimal("15.000"), Decimal("40.000"), 5),
        ("MILK-1L", "Fresh Whole Milk 1L", "Dairy", Decimal("62.00"), Decimal("54.00"), Decimal("8.000"), Decimal("5.000"), 2),
        ("OIL-1L", "Sunflower Oil 1L", "Oils", Decimal("165.00"), Decimal("130.00"), Decimal("10.000"), Decimal("120.000"), 7),
        ("SUGAR-1KG", "White Sugar 1kg", "Staples", Decimal("48.00"), Decimal("40.00"), Decimal("20.000"), Decimal("0.000"), 4),
    ]
    with SessionLocal() as db:
        db.add(SalesCoverageDeclaration(
            business_id=business_id, start_date=today - timedelta(days=120),
            end_date=today, business_timezone="Asia/Kolkata",
        ))
        batch = ImportBatch(
            business_id=business_id,
            dataset_type="products",
            original_filename="e2e-seed.csv",
            storage_key=f"e2e/{business_id}/{uuid.uuid4().hex}",
            file_size_bytes=512,
            file_sha256=hashlib.sha256(uuid.uuid4().bytes).hexdigest(),
            status="imported",
            total_rows=4,
            valid_rows=4,
            invalid_rows=0,
            imported_at=now,
            source_file_deleted_at=now,
        )
        db.add(batch)
        db.flush()

        for idx, (sku, name, cat, price, cost, reorder, qty, lead) in enumerate(specs, start=2):
            db.add(Product(
                business_id=business_id,
                import_batch_id=batch.id,
                source_row_number=idx,
                sku=sku,
                product_name=name,
                category=cat,
                selling_price=price,
                cost_price=cost,
                reorder_level=reorder,
                supplier_lead_time_days=lead,
            ))
        db.flush()

        inv_batch = ImportBatch(
            business_id=business_id,
            dataset_type="inventory",
            original_filename="e2e-inv.csv",
            storage_key=f"e2e/{business_id}/{uuid.uuid4().hex}",
            file_size_bytes=512,
            file_sha256=hashlib.sha256(uuid.uuid4().bytes).hexdigest(),
            status="imported",
            total_rows=4,
            valid_rows=4,
            invalid_rows=0,
            imported_at=now,
            source_file_deleted_at=now,
        )
        db.add(inv_batch)
        db.flush()

        for idx, (sku, _, _, _, cost, reorder, qty, _) in enumerate(specs, start=2):
            db.add(InventorySnapshot(
                business_id=business_id,
                import_batch_id=inv_batch.id,
                source_row_number=idx,
                snapshot_date=today,
                sku=sku,
                quantity_on_hand=qty,
                reorder_level=reorder,
                unit_cost=cost,
            ))

        sales_batch = ImportBatch(
            business_id=business_id,
            dataset_type="sales",
            original_filename="e2e-sales.csv",
            storage_key=f"e2e/{business_id}/{uuid.uuid4().hex}",
            file_size_bytes=4096,
            file_sha256=hashlib.sha256(uuid.uuid4().bytes).hexdigest(),
            status="imported",
            total_rows=105,
            valid_rows=105,
            invalid_rows=0,
            imported_at=now,
            source_file_deleted_at=now,
        )
        db.add(sales_batch)
        db.flush()

        row_num = 2
        for d_off in range(35, 0, -1):
            tx_dt = now - timedelta(days=d_off)
            tx_id = f"TX-{d_off:03d}"
            weekend_boost = 2 if tx_dt.weekday() in (5, 6) else 1
            for sku, _, _, price, _, _, _, _ in specs[:3]:
                qty = Decimal(str(2 * weekend_boost if sku != "MILK-1L" else 5 * weekend_boost))
                net = price * qty
                db.add(SalesLineItem(
                    business_id=business_id,
                    import_batch_id=sales_batch.id,
                    source_row_number=row_num,
                    transaction_id=tx_id,
                    transaction_date=tx_dt,
                    sku=sku,
                    quantity=qty,
                    unit_price=price,
                    discount_amount=Decimal("0.00"),
                    tax_amount=Decimal("0.00"),
                    net_amount=net,
                ))
                row_num += 1
        db.commit()
    return skus


@pytest.fixture
def e2e_cleanup(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "BACKUP_STORAGE_DIR", tmp_path)
    users, businesses = [], []
    yield users, businesses
    with SessionLocal() as db:
        if businesses:
            db.execute(delete(Business).where(Business.id.in_(businesses)))
        if users:
            db.execute(delete(User).where(User.id.in_(users)))
        db.commit()


def test_full_dajis_v2_end_to_end_lifecycle(e2e_cleanup, monkeypatch):
    users, businesses = e2e_cleanup
    suffix = uuid.uuid4().hex[:8]
    owner = _register_and_login(f"owner-{suffix}@example.com", full_name="Owner User")
    users.append(uuid.UUID(owner["user_id"]))
    outsider = _register_and_login(f"outsider-{suffix}@example.com", full_name="Outsider User")
    users.append(uuid.UUID(outsider["user_id"]))
    hdr = owner["headers"]

    # Create business
    biz_resp = client.post(
        "/api/v1/businesses/",
        json={"name": f"DAJIS V2 Market {suffix}", "business_type": "supermarket", "timezone": "Asia/Kolkata"},
        headers=hdr,
    )
    assert biz_resp.status_code == 201, biz_resp.text
    biz_id = biz_resp.json()["id"]
    businesses.append(uuid.UUID(biz_id))
    _seed_supermarket_data(uuid.UUID(biz_id))

    # Cross-tenant isolation check: outsider must get 404 on DAJIS 2.0 endpoints
    assert client.get(f"/api/v1/businesses/{biz_id}/integrations/connections", headers=outsider["headers"]).status_code == 404
    assert client.get(f"/api/v1/businesses/{biz_id}/inventory/intelligence", headers=outsider["headers"]).status_code == 404
    assert client.get(f"/api/v1/businesses/{biz_id}/backups", headers=outsider["headers"]).status_code == 404

    # 1. Integrations: connector registry, webhook creation, HMAC check, idempotent ingest
    conns_spec = client.get(f"/api/v1/businesses/{biz_id}/integrations/connectors", headers=hdr)
    assert conns_spec.status_code == 200 and len(conns_spec.json()["connectors"]) == 12

    wh_secret = "super-secret-hmac-key"
    conn_resp = client.post(
        f"/api/v1/businesses/{biz_id}/integrations/connections",
        json={"connector_key": "generic_webhook", "display_name": "POS Webhook", "credentials": {"webhook_secret": wh_secret}},
        headers=hdr,
    )
    assert conn_resp.status_code == 201, conn_resp.text
    conn_id = conn_resp.json()["id"]
    assert conn_resp.json()["status"] == "pending_auth"  # never falsely connected before test!

    test_resp = client.post(f"/api/v1/businesses/{biz_id}/integrations/connections/{conn_id}/test", headers=hdr)
    assert test_resp.status_code == 200 and test_resp.json()["verified"] is True

    # Signed webhook ingestion + duplicate idempotency
    payload_bytes = json.dumps({
        "transaction_id": "WH-TX-1",
        "sku": "RICE-5KG",
        "quantity": 1,
        "unit_price": 520,
        "net_amount": 520,
    }).encode("utf-8")
    good_sig = "sha256=" + hmac.new(wh_secret.encode(), payload_bytes, hashlib.sha256).hexdigest()

    bad_wh = client.post(
        f"/api/v1/businesses/{biz_id}/integrations/connections/{conn_id}/webhooks?event_type=sales.created",
        content=payload_bytes,
        headers={**hdr, "Content-Type": "application/json", "X-Idempotency-Key": "evt-1", "X-DAJIS-Signature": "bad"},
    )
    assert bad_wh.status_code == 401

    ok_wh = client.post(
        f"/api/v1/businesses/{biz_id}/integrations/connections/{conn_id}/webhooks?event_type=sales.created",
        content=payload_bytes,
        headers={**hdr, "Content-Type": "application/json", "X-Idempotency-Key": "evt-1", "X-DAJIS-Signature": good_sig},
    )
    assert ok_wh.status_code == 200 and ok_wh.json()["records_imported"] == 1

    dup_wh = client.post(
        f"/api/v1/businesses/{biz_id}/integrations/connections/{conn_id}/webhooks?event_type=sales.created",
        content=payload_bytes,
        headers={**hdr, "Content-Type": "application/json", "X-Idempotency-Key": "evt-1", "X-DAJIS-Signature": good_sig},
    )
    assert dup_wh.status_code == 200 and dup_wh.json()["status"] == "duplicate"

    # Commercial connector stays pending_auth honestly
    sq_conn = client.post(
        f"/api/v1/businesses/{biz_id}/integrations/connections",
        json={"connector_key": "square_pos", "display_name": "Square Demo", "credentials": {"access_token": "tok_1234", "location_id": "LOC1"}},
        headers=hdr,
    )
    assert sq_conn.status_code == 201 and sq_conn.json()["status"] == "pending_auth"
    sq_test = client.post(f"/api/v1/businesses/{biz_id}/integrations/connections/{sq_conn.json()['id']}/test", headers=hdr)
    assert sq_test.status_code == 200 and sq_test.json()["verified"] is False

    # An unauthenticated endpoint response must never verify API credentials.
    rest_conn = client.post(
        f"/api/v1/businesses/{biz_id}/integrations/connections",
        json={
            "connector_key": "generic_rest_api",
            "display_name": "Generic REST verification test",
            "credentials": {
                "base_url": "https://example.com/api",
                "api_key": "test-only-key",
            },
        },
        headers=hdr,
    )
    assert rest_conn.status_code == 201, rest_conn.text
    rest_id = rest_conn.json()["id"]

    for status_code in (200, 401, 403, 404, 500):
        monkeypatch.setattr(
            "app.services.integrations.engine.probe_endpoint",
            lambda _url, status=status_code: status,
        )
        result = client.post(
            f"/api/v1/businesses/{biz_id}/integrations/connections/{rest_id}/test",
            headers=hdr,
        )
        assert result.status_code == 200, result.text
        payload = result.json()
        assert payload["verified"] is False
        assert payload["status"] == ("pending_auth" if status_code < 500 else "error")

        checks = {
            item["name"]: item
            for item in payload["diagnostics"]["checks"]
        }
        assert checks["endpoint_reachability"]["ok"] is True
        assert checks["endpoint_reachability"]["http_status"] == status_code
        assert checks["provider_authorization"]["ok"] is False

    # 2. Advanced Inventory Intelligence + Supplier + PO
    sup = client.post(f"/api/v1/businesses/{biz_id}/inventory/suppliers", json={"name": "Fresh Agro Foods", "default_lead_time_days": 5}, headers=hdr)
    assert sup.status_code == 201
    po = client.post(
        f"/api/v1/businesses/{biz_id}/inventory/purchase-orders",
        json={"po_number": "PO-1001", "supplier_id": sup.json()["id"], "items": [{"sku": "MILK-1L", "ordered_quantity": 50, "unit_cost": 54}]},
        headers=hdr,
    )
    assert po.status_code == 201
    inv = client.get(f"/api/v1/businesses/{biz_id}/inventory/intelligence", headers=hdr)
    assert inv.status_code == 200
    assert inv.json()["inventory_safety"]["status"] == "unverified"
    assert inv.json()["summary"]["out_of_stock_count"] is None
    assert inv.json()["replenishment_plan"] == []
    assert any(r["sku"] == "SUGAR-1KG" and Decimal(r["quantity_on_hand"]) == 0
               for r in inv.json()["observations"])
    assert inv.json()["summary"]["catalogue_sku_count"] == 4

    # 3. Advanced Forecasting (org + SKU + weekly)
    fc = client.get(f"/api/v1/businesses/{biz_id}/predictive/advanced-forecast?horizon_days=14", headers=hdr)
    assert fc.status_code == 200 and fc.json()["status"] == "ok" and len(fc.json()["forecast"]) == 14
    fc_sku = client.get(f"/api/v1/businesses/{biz_id}/predictive/advanced-forecast?scope=sku&sku=RICE-5KG&granularity=weekly", headers=hdr)
    assert fc_sku.status_code == 200 and fc_sku.json()["status"] == "ok"

    # 5. Customer Intelligence 2.0 (ingest + RFM + market basket)
    for idx, (cid, days_ago, amt) in enumerate([("C1", 2, 1200), ("C1", 10, 950), ("C2", 95, 500), ("C3", 1, 2200)]):
        tx_r = client.post(
            f"/api/v1/businesses/{biz_id}/customers/transactions",
            json={
                "external_customer_id": cid,
                "email": f"{cid.lower()}@example.com",
                "phone": "+919876543210",
                "transaction_id": f"CTX-{idx}-{suffix}",
                "transaction_date": (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat(),
                "gross_amount": amt,
                "net_amount": amt,
                "estimated_cost": round(amt * 0.75, 2),
                "item_count": 3,
            },
            headers=hdr,
        )
        assert tx_r.status_code == 201, tx_r.text
    cust = client.get(f"/api/v1/businesses/{biz_id}/customers/intelligence-v2", headers=hdr)
    assert cust.status_code == 200 and cust.json()["summary"]["active_customers"] == 3
    assert cust.json()["market_basket"]["multi_item_transactions"] >= 35
    # Verify PII masking
    assert "c1@example.com" not in json.dumps(cust.json())

    # 4. Competitor Discovery (manual candidate -> approve -> product match -> price comparison)
    cand = client.post(
        f"/api/v1/businesses/{biz_id}/market/discovery/candidates",
        json={"name": "City Fresh Mart", "discovery_channel": "local_chain", "city": "Hyderabad", "source_name": "manual_e2e", "address": "Banjara Hills"},
        headers=hdr,
    )
    assert cand.status_code == 201 and cand.json()["created"] == 1
    cand_id = cand.json()["candidate_ids"][0]
    rev = client.post(f"/api/v1/businesses/{biz_id}/market/discovery/candidates/{cand_id}/review", json={"decision": "approved"}, headers=hdr)
    assert rev.status_code == 200 and rev.json()["promoted_competitor_id"] is not None
    comp_id = rev.json()["promoted_competitor_id"]

    match = client.post(
        f"/api/v1/businesses/{biz_id}/market/discovery/matches",
        json={
            "competitor_id": comp_id,
            "local_sku": "RICE-5KG",
            "competitor_product_name": "Basmati Rice 5kg",
            "package_size": "5kg",
            "observed_price": 460.00,
        },
        headers=hdr,
    )
    assert match.status_code == 201 and match.json()["match_classification"] in ("exact", "high_confidence_probable")
    comps = client.get(f"/api/v1/businesses/{biz_id}/market/discovery/comparisons", headers=hdr)
    assert comps.status_code == 200 and len(comps.json()["comparisons"]) == 1

    # 11. Pricing Intelligence + What-If + Owner Approval
    pi = client.get(f"/api/v1/businesses/{biz_id}/pricing/intelligence", headers=hdr)
    assert pi.status_code == 200 and pi.json()["summary"]["low_margin_count"] >= 1  # MILK-1L margin ~12.9%
    scen = client.post(
        f"/api/v1/businesses/{biz_id}/pricing/scenarios",
        json={"sku": "MILK-1L", "proposed_price": 65.10, "assumed_elasticity": -1.2, "save": True},
        headers=hdr,
    )
    assert scen.status_code == 201 and scen.json()["requires_owner_approval"] is True
    duplicate = client.post(
        f"/api/v1/businesses/{biz_id}/pricing/scenarios",
        json={"sku": "MILK-1L", "proposed_price": 65.10, "assumed_elasticity": -1.2, "save": True},
        headers=hdr,
    )
    assert duplicate.status_code == 201
    assert duplicate.json()["reused_existing_draft"] is True
    assert duplicate.json()["scenario_id"] == scen.json()["scenario_id"]
    dec = client.post(
        f"/api/v1/businesses/{biz_id}/pricing/scenarios/{scen.json()['scenario_id']}/decision",
        json={"decision": "approved"},
        headers=hdr,
    )
    assert dec.status_code == 200 and dec.json()["status"] == "approved"

    # 6 & 10. Alerts, Monitoring Worker & Owner Briefing
    mon = client.post(f"/api/v1/businesses/{biz_id}/monitoring/run?generate_briefing=true", headers=hdr)
    assert mon.status_code == 200 and mon.json()["status"] == "completed" and mon.json()["alerts_created"] >= 1
    alerts = client.get(f"/api/v1/businesses/{biz_id}/alerts", headers=hdr)
    assert alerts.status_code == 200 and alerts.json()["open_count"] >= 1
    first_alert_id = alerts.json()["alerts"][0]["id"]
    ack = client.patch(f"/api/v1/businesses/{biz_id}/alerts/{first_alert_id}", json={"status": "acknowledged"}, headers=hdr)
    assert ack.status_code == 200 and ack.json()["status"] == "acknowledged"

    briefs = client.get(f"/api/v1/businesses/{biz_id}/briefings", headers=hdr)
    assert briefs.status_code == 200 and len(briefs.json()["briefings"]) >= 1

    # 4 & 9. Advisor 2.0 + Multi-Intelligence Collaboration + SSE + WebSocket
    adv = client.post(f"/api/v1/businesses/{biz_id}/advisor/ask", json={"question": "Why is my profit decreasing?"}, headers=hdr)
    assert adv.status_code == 200 and adv.json()["structured_answer"]["1_what_happened"]
    run_id = adv.json()["run_id"]
    sse = client.get(f"/api/v1/businesses/{biz_id}/collaboration/runs/{run_id}/stream", headers=hdr)
    assert sse.status_code == 200 and "event: plan_created" in sse.text and "event: run_completed" in sse.text
    # Unauthenticated WebSocket must be rejected
    try:
        with client.websocket_connect(f"/api/v1/businesses/{biz_id}/collaboration/runs/{run_id}/ws"):
            raise AssertionError("Unauthenticated WebSocket was unexpectedly accepted!")
    except Exception:
        pass

    # Cross-tenant WebSocket must be rejected
    try:
        with client.websocket_connect(f"/api/v1/businesses/{biz_id}/collaboration/runs/{run_id}/ws", headers=outsider["headers"]):
            raise AssertionError("Outsider WebSocket was unexpectedly accepted!")
    except Exception:
        pass

    with client.websocket_connect(f"/api/v1/businesses/{biz_id}/collaboration/runs/{run_id}/ws", headers=hdr) as ws:
        msgs = []
        while True:
            msg = ws.receive_json()
            msgs.append(msg)
            if msg.get("event_type") == "stream_end":
                break
        assert any(m.get("event_type") == "plan_created" for m in msgs)
        assert any(m.get("event_type") == "run_completed" for m in msgs)

    # 8. Multilingual Voice Companion (English, Telugu, Hindi)
    for lang, text in [("en", "How are my sales?"), ("te", "నా అమ్మకాలు ఎలా ఉన్నాయి?"), ("hi", "मेरी बिक्री कैसी है?")]:
        v = client.post(f"/api/v1/businesses/{biz_id}/voice/query", json={"transcript_text": text, "language_code": "auto"}, headers=hdr)
        assert v.status_code == 201, v.text
        assert v.json()["detected_language"] == lang

    # 7. Multi-store, Audit Logs, and REAL Backup -> Verify -> Delete -> Dry-Run -> Restore Round-Trip
    st = client.post(f"/api/v1/businesses/{biz_id}/stores", json={"code": "HYD-MAIN", "name": "Hyderabad Flagship", "city": "Hyderabad", "is_primary": True}, headers=hdr)
    assert st.status_code == 201
    store_id = st.json()["id"]
    cmp = client.get(f"/api/v1/businesses/{biz_id}/stores/comparison", headers=hdr)
    assert cmp.status_code == 200 and cmp.json()["store_count"] == 1

    logs = client.get(f"/api/v1/businesses/{biz_id}/audit-logs", headers=hdr)
    assert logs.status_code == 200 and len(logs.json()["logs"]) >= 3

    bak = client.post(f"/api/v1/businesses/{biz_id}/backups", headers=hdr)
    assert bak.status_code == 201, bak.text
    backup_id = bak.json()["backup_id"]
    assert bak.json()["credentials_excluded"] is True

    ver = client.post(f"/api/v1/businesses/{biz_id}/backups/{backup_id}/verify", headers=hdr)
    assert ver.status_code == 200 and ver.json()["valid"] is True and ver.json()["checksum_matched"] is True

    # Keep the original snapshot so each verifier failure can be tested safely.
    backup_path = settings.BACKUP_STORAGE_DIR / f"{backup_id}.json"
    checksum_path = settings.BACKUP_STORAGE_DIR / f"{backup_id}.sha256"
    original_backup = backup_path.read_bytes()
    original_checksum = checksum_path.read_bytes()

    # Modified backup bytes must fail checksum verification.
    backup_path.write_bytes(original_backup + b"tampered")
    tampered = client.post(
        f"/api/v1/businesses/{biz_id}/backups/{backup_id}/verify", headers=hdr
    )
    assert tampered.status_code == 404
    assert "checksum" in tampered.json()["detail"].lower()
    backup_path.write_bytes(original_backup)

    # A missing checksum sidecar must fail closed.
    checksum_path.unlink()
    missing_checksum = client.post(
        f"/api/v1/businesses/{biz_id}/backups/{backup_id}/verify", headers=hdr
    )
    assert missing_checksum.status_code == 404
    assert "checksum is missing" in missing_checksum.json()["detail"].lower()
    checksum_path.write_bytes(original_checksum)

    # Even with a matching checksum, incomplete table coverage must be rejected.
    incomplete_payload = json.loads(original_backup.decode("utf-8"))
    incomplete_payload["tables"].pop("stores")
    incomplete_payload["counts"].pop("stores")
    incomplete_bytes = json.dumps(
        incomplete_payload, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    backup_path.write_bytes(incomplete_bytes)
    incomplete_checksum = hashlib.sha256(incomplete_bytes).hexdigest()
    checksum_path.write_text(
        f"{incomplete_checksum}  {backup_path.name}\n", encoding="utf-8"
    )
    incomplete = client.post(
        f"/api/v1/businesses/{biz_id}/backups/{backup_id}/verify", headers=hdr
    )
    assert incomplete.status_code == 404
    assert "coverage is incomplete" in incomplete.json()["detail"].lower()

    # A matching checksum does not make an invalid row schema restorable.
    malformed_payload = json.loads(original_backup.decode("utf-8"))
    malformed_payload["tables"]["stores"][0]["unexpected"] = "value"
    malformed_bytes = json.dumps(
        malformed_payload, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    backup_path.write_bytes(malformed_bytes)
    malformed_checksum = hashlib.sha256(malformed_bytes).hexdigest()
    checksum_path.write_text(
        f"{malformed_checksum}  {backup_path.name}\n", encoding="utf-8"
    )
    malformed = client.post(
        f"/api/v1/businesses/{biz_id}/backups/{backup_id}/verify", headers=hdr
    )
    assert malformed.status_code == 404
    assert "row structure" in malformed.json()["detail"].lower()

    # Restore the original, valid backup files before testing recovery.
    backup_path.write_bytes(original_backup)
    checksum_path.write_bytes(original_checksum)

    # Delete a store record, verify dry-run detects 1 missing row, apply restore, verify recovered!
    with SessionLocal() as db:
        s_row = db.get(Store, uuid.UUID(store_id))
        assert s_row is not None
        db.delete(s_row)
        db.commit()

    dry = client.post(f"/api/v1/businesses/{biz_id}/backups/{backup_id}/restore", json={"dry_run": True}, headers=hdr)
    assert dry.status_code == 200 and dry.json()["would_restore"]["stores"] == 1

    # Dry-run must not write the missing record.
    with SessionLocal() as db:
        assert db.get(Store, uuid.UUID(store_id)) is None

    # Simulate an audit failure after restore rows have been flushed.
    # The API transaction must roll back the restored rows as well.
    def fail_audit_event(*args, **kwargs):
        raise RuntimeError("simulated audit write failure")

    with monkeypatch.context() as patch:
        patch.setattr(
            "app.api.routes.organization.record_audit_event",
            fail_audit_event,
        )
        failed_restore = client.post(
            f"/api/v1/businesses/{biz_id}/backups/{backup_id}/restore",
            json={"dry_run": False},
            headers=hdr,
        )
        assert failed_restore.status_code == 500, failed_restore.text

    with SessionLocal() as db:
        assert db.get(Store, uuid.UUID(store_id)) is None

    # A normal restore should now commit both the record and its audit event.
    applied = client.post(f"/api/v1/businesses/{biz_id}/backups/{backup_id}/restore", json={"dry_run": False}, headers=hdr)
    assert applied.status_code == 200 and applied.json()["restored"]["stores"] == 1

    # Repeating the restore must be idempotent.
    repeated = client.post(f"/api/v1/businesses/{biz_id}/backups/{backup_id}/restore", json={"dry_run": False}, headers=hdr)
    assert repeated.status_code == 200
    assert repeated.json()["total_restored"] == 0
    assert repeated.json()["restored"]["stores"] == 0
    assert repeated.json()["skipped_existing"]["stores"] == 1

    with SessionLocal() as db:
        recovered = db.get(Store, uuid.UUID(store_id))
        assert recovered is not None and recovered.code == "HYD-MAIN"
