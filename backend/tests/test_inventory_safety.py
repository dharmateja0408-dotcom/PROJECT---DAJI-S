from datetime import date
from decimal import Decimal
from uuid import UUID

from app.db.models import Store, StoreInventorySnapshot, PurchaseOrder, PurchaseOrderItem
from app.db.session import SessionLocal
from app.services.alerts_engine import evaluate_business_alerts
from app.services.inventory_safety import INVENTORY_ALERT_CATEGORIES
from app.services.organization_service import get_branch_comparison
from app.services.assistant import _build_product_attention_summary
from test_inventory_analytics import client, create_user, create_business, seed_inventory, cleanup


def test_partial_lots_orders_and_reservations_never_become_verified_stock():
    user_id, headers = create_user()
    businesses = []
    try:
        business_id = create_business(headers)["id"]
        businesses.append(business_id)
        seed_inventory(business_id)
        bid = UUID(business_id)
        with SessionLocal() as db:
            stores = [Store(business_id=bid, code=f"S{i}", name=f"Store {i}") for i in range(2)]
            db.add_all(stores)
            db.flush()
            for store, sku, day, lot, qty in (
                (stores[0], "SKU-A", 16, "L1", 100),
                (stores[0], "SKU-A", 18, "L1", 10),
                (stores[0], "SKU-A", 18, "L2", 4),
                (stores[1], "SKU-A", 18, "L1", 7),
                (stores[0], "SKU-B", 18, None, 0),
            ):
                db.add(StoreInventorySnapshot(
                    business_id=bid, store_id=store.id, sku=sku, snapshot_date=date(2026, 12, day),
                    lot_number=lot, quantity_on_hand=Decimal(qty), reserved_quantity=Decimal("3"),
                    incoming_quantity=Decimal("5"),
                ))
            for status, received in (("ordered", 0), ("partially_received", 2), ("received", 10), ("cancelled", 0)):
                po = PurchaseOrder(business_id=bid, store_id=stores[0].id,
                                   po_number=f"PO-{status}", status=status, total_cost=Decimal("10"))
                db.add(po)
                db.flush()
                db.add(PurchaseOrderItem(business_id=bid, purchase_order_id=po.id, sku="SKU-A",
                                         ordered_quantity=Decimal("10"), received_quantity=Decimal(received),
                                         unit_cost=Decimal("1")))
            db.commit()
            branches = get_branch_comparison(db, business_id=bid)
            assert branches["consolidated_inventory_units"] is None
            assert all(b["inventory_units"] is None for b in branches["branches"])
            evaluate_business_alerts(db, business_id=bid)
        response = client.get(f"/api/v1/businesses/{bid}/inventory/intelligence", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data["inventory_safety"]["status"] == "unverified"
        for key in ("total_units_on_hand", "total_available_units", "total_reserved_units",
                    "total_incoming_units", "stockout_risk_count", "recommended_replenishment_cost"):
            assert data["summary"][key] is None
        assert data["items"] == data["replenishment_plan"] == data["expiry_risks"] == []
        store_rows = [r for r in data["observations"] if r["source"] == "store"]
        assert len(store_rows) == 5
        assert len({r["store_id"] for r in store_rows}) == 2
        assert {r["lot_number"] for r in store_rows if r["lot_number"]} == {"L1", "L2"}
        alerts = client.get(f"/api/v1/businesses/{bid}/alerts", headers=headers).json()["alerts"]
        assert not any(a["category"] in INVENTORY_ALERT_CATEGORIES for a in alerts)
        decision = client.get(f"/api/v1/businesses/{bid}/decisions/recommendations", headers=headers)
        assert decision.status_code == 200
        assert not any(r["rule_id"] in {"INV-001", "INV-002", "INV-003"}
                       for r in decision.json()["recommendations"])
        sales = client.get(f"/api/v1/businesses/{bid}/sales/summary", headers=headers)
        assert sales.status_code == 200
    finally:
        cleanup([user_id], businesses)


def test_assistant_rejects_unverified_current_stock_even_if_products_are_supplied():
    context = {"inventory": {"inventory_safety": {"status": "unverified"}, "products": [
        {"sku": "A", "stock_status": "out_of_stock", "quantity_on_hand": "0"}
    ]}, "availability": {"products": []}}
    assert _build_product_attention_summary(context, {"recommendations": []})["current_inventory_risks"] == []


def test_historical_inventory_alert_is_not_presented_as_actionable():
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.api.routes.alerts_monitoring import _ser_alert

    now = datetime.now(timezone.utc)
    alert = SimpleNamespace(id="alert", rule_key="stockout_risk_days", category="stockout_risk",
                            status="open", occurrence_count=1, detected_at=now, last_seen_at=now,
                            acknowledged_at=None, resolved_at=None, resolution_note=None)
    result = _ser_alert(alert)
    assert result["verification_status"] == "unverified"
    assert result["recommended_action"] is None
    assert result["evidence"] == {}


def test_historical_inventory_decision_is_not_restored_as_current():
    from types import SimpleNamespace
    from app.services.decision_tracking import merge_open_tracked_recommendations

    state = SimpleNamespace(status="accepted", recommendation_id="old",
                            recommendation_snapshot={"rule_id": "INV-001", "recommended_action": "Order"})
    assert merge_open_tracked_recommendations([], [state]) == []
    assert state.recommendation_snapshot["recommended_action"] == "Order"
