"""Comprehensive SYNTHETIC demo data generator for DAJIS 2.0 live website testing.

Creates an isolated demo business:
    "DAJIS Demo Retail Business — SYNTHETIC DATA"

Strictly never modifies, overwrites, or deletes any existing business records.
All simulated competitor observations are explicitly marked SYNTHETIC / DEMO.
"""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import os
import random
import uuid

from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.security import hash_password
from app.core.security_utils import mask_email, mask_phone
from app.db.models import (
    Business,
    BusinessMembership,
    CompetitorCandidate,
    CompetitorProductMapping,
    CompetitorProductMatch,
    CustomerFeedback,
    CustomerRecord,
    CustomerTransaction,
    ImportBatch,
    InventoryMovement,
    InventorySnapshot,
    MarketCompetitor,
    MarketDataSource,
    MarketObservation,
    PricingHistory,
    Product,
    ProductAvailability,
    PurchaseOrder,
    PurchaseOrderItem,
    SalesCoverageDeclaration,
    SalesLineItem,
    Store,
    StoreInventorySnapshot,
    Supplier,
    User,
)
from app.db.session import SessionLocal

RNG = random.Random(20261222)

DEMO_EMAIL = os.environ.get("DAJIS_DEMO_EMAIL", "demo-owner@example.com")
DEMO_PASSWORD = os.environ.get("DAJIS_DEMO_PASSWORD", "DemoRetail!2026")
DEMO_BUSINESS_NAME = "DAJIS Demo Retail Business — SYNTHETIC DATA"

# 50 realistic supermarket products: (sku, name, category, unit, price, cost, lead_time_days, base_daily_qty, profile)
# profile: "normal" | "star" | "declining" | "oos" | "risk" | "overstock" | "dead" | "low_margin" | "no_cost"
PRODUCTS_SPEC = [
    ("GRN-001", "Basmati Rice 5kg", "Grains & Staples", "bag", 520, 405, 5, 6.0, "star"),
    ("GRN-002", "Sona Masoori Rice 10kg", "Grains & Staples", "bag", 640, 515, 6, 4.5, "normal"),
    ("GRN-003", "Whole Wheat Atta 5kg", "Grains & Staples", "bag", 265, 208, 4, 8.0, "star"),
    ("GRN-004", "Toor Dal 1kg", "Grains & Staples", "pack", 168, 134, 5, 7.0, "normal"),
    ("GRN-005", "Moong Dal 1kg", "Grains & Staples", "pack", 142, 112, 5, 4.0, "normal"),
    ("GRN-006", "Chana Dal 1kg", "Grains & Staples", "pack", 108, 86, 5, 3.8, "normal"),
    ("GRN-007", "White Sugar 1kg", "Grains & Staples", "pack", 48, 42, 4, 9.0, "oos"),
    ("GRN-008", "Iodized Salt 1kg", "Grains & Staples", "pack", 28, 21, 3, 7.5, "normal"),
    ("DRY-001", "Fresh Whole Milk 1L", "Dairy & Eggs", "carton", 64, 56, 2, 16.0, "risk"),
    ("DRY-002", "Toned Milk 500ml", "Dairy & Eggs", "pouch", 29, 25, 2, 18.0, "low_margin"),
    ("DRY-003", "Farm Fresh Eggs 12pk", "Dairy & Eggs", "tray", 88, 70, 3, 9.5, "star"),
    ("DRY-004", "Greek Yogurt 400g", "Dairy & Eggs", "tub", 115, 88, 3, 3.2, "declining"),
    ("DRY-005", "Salted Butter 500g", "Dairy & Eggs", "pack", 285, 226, 4, 3.5, "normal"),
    ("DRY-006", "Paneer Fresh 200g", "Dairy & Eggs", "pack", 95, 74, 2, 5.5, "risk"),
    ("DRY-007", "Cheese Slices 200g", "Dairy & Eggs", "pack", 145, 110, 4, 2.8, "normal"),
    ("OIL-001", "Sunflower Oil 1L", "Cooking Oils", "pouch", 158, 128, 7, 7.2, "overstock"),
    ("OIL-002", "Groundnut Oil 1L", "Cooking Oils", "bottle", 215, 172, 7, 3.8, "normal"),
    ("OIL-003", "Mustard Oil 1L", "Cooking Oils", "bottle", 190, 152, 6, 3.0, "declining"),
    ("OIL-004", "Extra Virgin Olive Oil 500ml", "Cooking Oils", "bottle", 540, 410, 10, 0.9, "overstock"),
    ("OIL-005", "Pure Cow Ghee 500ml", "Cooking Oils", "jar", 385, 315, 6, 2.6, "normal"),
    ("BEV-001", "Assam Gold Tea 500g", "Beverages", "pack", 280, 212, 5, 4.2, "star"),
    ("BEV-002", "Instant Coffee 100g", "Beverages", "jar", 245, 185, 6, 3.1, "normal"),
    ("BEV-003", "Orange Juice 1L", "Beverages", "carton", 125, 94, 4, 4.5, "risk"),
    ("BEV-004", "Mineral Water 1L", "Beverages", "bottle", 20, 12, 2, 22.0, "oos"),
    ("BEV-005", "Green Tea Bags 25pk", "Beverages", "box", 165, 120, 7, 1.8, "overstock"),
    ("BEV-006", "Dark Cocoa Drink Mix 400g", "Beverages", "jar", 220, 170, 6, 2.1, "declining"),
    ("SNK-001", "Salted Potato Chips 100g", "Snacks", "pack", 40, 28, 4, 11.0, "normal"),
    ("SNK-002", "Roasted Almonds 250g", "Snacks", "pack", 295, 220, 8, 2.5, "normal"),
    ("SNK-003", "Digestive Biscuits 400g", "Snacks", "pack", 85, 62, 4, 6.2, "normal"),
    ("SNK-004", "Wholegrain Oats 1kg", "Snacks", "pack", 185, 138, 6, 3.4, "normal"),
    ("SNK-005", "Peanut Butter Crunchy 340g", "Snacks", "jar", 195, 142, 7, 2.2, "normal"),
    ("SNK-006", "Spicy Mixture 200g", "Snacks", "pack", 65, 46, 5, 5.0, "normal"),
    ("SNK-007", "Exotic Trail Mix 150g", "Snacks", "pack", 240, 180, 10, 0.2, "dead"),
    ("PRD-001", "Fresh Onions 1kg", "Fresh Produce", "kg", 42, 30, 2, 14.0, "normal"),
    ("PRD-002", "Fresh Tomatoes 1kg", "Fresh Produce", "kg", 38, 26, 2, 15.0, "risk"),
    ("PRD-003", "Potatoes 1kg", "Fresh Produce", "kg", 32, 22, 2, 13.0, "normal"),
    ("PRD-004", "Bananas 1 Dozen", "Fresh Produce", "dozen", 60, 44, 1, 10.0, "normal"),
    ("PRD-005", "Apples Shimla 1kg", "Fresh Produce", "kg", 175, 132, 3, 4.2, "normal"),
    ("PRD-006", "Spinach Bunch", "Fresh Produce", "bunch", 25, 16, 1, 8.0, "oos"),
    ("PCR-001", "Herbal Shampoo 340ml", "Personal Care", "bottle", 265, 190, 7, 2.2, "normal"),
    ("PCR-002", "Antibacterial Soap 4pk", "Personal Care", "pack", 148, 108, 6, 4.0, "normal"),
    ("PCR-003", "Fluoride Toothpaste 150g", "Personal Care", "tube", 98, 70, 5, 5.5, "normal"),
    ("PCR-004", "Moisturizing Lotion 200ml", "Personal Care", "bottle", 210, 152, 8, 1.5, "declining"),
    ("PCR-005", "Organic Face Serum 30ml", "Personal Care", "bottle", 650, None, 12, 0.4, "no_cost"),
    ("HHD-001", "Liquid Detergent 1L", "Household", "bottle", 240, 178, 6, 3.8, "normal"),
    ("HHD-002", "Dishwash Gel 500ml", "Household", "bottle", 118, 86, 5, 4.6, "normal"),
    ("HHD-003", "Floor Cleaner 1L", "Household", "bottle", 160, 114, 5, 3.2, "normal"),
    ("HHD-004", "Kitchen Paper Towels 2pk", "Household", "pack", 140, 96, 6, 3.0, "overstock"),
    ("HHD-005", "Microfiber Mop Refill", "Household", "each", 295, 210, 12, 0.1, "dead"),
    ("HHD-006", "Aroma Room Diffuser Set", "Household", "each", 499, None, 14, 0.1, "dead"),
]

SUPPLIERS_SPEC = [
    ("Sri Sai Agro Mills (DEMO)", 5, 96.5),
    ("Deccan Dairy Cooperative (DEMO)", 2, 98.0),
    ("Golden Harvest Oils (DEMO)", 7, 92.0),
    ("Assam Valley Estates (DEMO)", 6, 94.5),
    ("Hyderabad Fresh Farms (DEMO)", 2, 90.0),
    ("Prime Snacks Distributors (DEMO)", 5, 93.0),
    ("Lotus Personal Care Pvt (DEMO)", 8, 95.0),
    ("CleanHome Wholesale (DEMO)", 6, 91.5),
    ("Southern Staples Hub (DEMO)", 4, 88.5),
    ("Apex Import Traders (DEMO)", 12, 85.0),
]

FEEDBACK_TEMPLATES = [
    (5, "Very fresh produce and fast checkout at the Banjara Hills branch.", "in_store"),
    (5, "Great prices on Basmati Rice and cooking oil this week!", "google"),
    (4, "Good product variety, milk and eggs are consistently fresh.", "app"),
    (4, "Helpful staff and clean aisles. Slightly busy on weekends.", "in_store"),
    (3, "Average experience — orange juice was out of stock twice this month.", "app"),
    (3, "Prices are okay but competitor down the road runs better oil discounts.", "whatsapp"),
    (2, "Mineral water and spinach were unavailable in the evening.", "in_store"),
    (2, "Yogurt batch was close to expiry date, please check rotation.", "app"),
    (1, "Very disappointed — long queue and white sugar was completely out of stock.", "google"),
    (5, "Best supermarket for monthly grocery bundles. Love the tea and atta.", "whatsapp"),
]

BASKET_AFFINITIES = [
    ("GRN-001", "GRN-004"),  # Rice + Toor Dal
    ("GRN-003", "OIL-001"),  # Atta + Sunflower Oil
    ("DRY-001", "DRY-003"),  # Milk + Eggs
    ("BEV-001", "SNK-003"),  # Tea + Digestive Biscuits
    ("HHD-001", "HHD-002"),  # Detergent + Dishwash Gel
]


def _make_batch(db, business_id: uuid.UUID, dataset_type: str, filename: str, rows: int, now: datetime) -> ImportBatch:
    b = ImportBatch(
        business_id=business_id,
        dataset_type=dataset_type,
        original_filename=filename,
        storage_key=f"synthetic-demo/{business_id}/{dataset_type}/{uuid.uuid4().hex}",
        file_size_bytes=max(100, rows * 64),
        file_sha256=hashlib.sha256(f"{business_id}:{dataset_type}:{filename}:{uuid.uuid4().hex}".encode()).hexdigest(),
        status="imported",
        total_rows=rows,
        valid_rows=rows,
        invalid_rows=0,
        imported_at=now,
        source_file_deleted_at=now,
    )
    db.add(b)
    db.flush()
    return b


def main():
    if (settings.APP_ENV != "development"
            or make_url(settings.DATABASE_URL).database != "dajis_v2_sandbox"
            or os.environ.get("ALLOW_SYNTHETIC_DEMO_SEED") != "true"):
        raise RuntimeError("Synthetic seed requires an explicitly opted-in development dajis_v2_sandbox database.")
    now = datetime.now(timezone.utc)
    today = now.date()

    with SessionLocal() as db:
        # Never duplicate or overwrite existing business data
        existing_biz = db.execute(
            select(Business).where(Business.name == DEMO_BUSINESS_NAME)
        ).scalar_one_or_none()
        if existing_biz is not None:
            print(f"ALREADY EXISTS: '{DEMO_BUSINESS_NAME}' (id={existing_biz.id}). Leaving existing data untouched.")
            return

        # 1. Demo owner user
        user = db.execute(select(User).where(func.lower(User.email) == DEMO_EMAIL.lower())).scalar_one_or_none()
        if user is None:
            user = User(
                email=DEMO_EMAIL,
                full_name="DAJIS Demo Owner (Synthetic)",
                password_hash=hash_password(DEMO_PASSWORD),
                is_active=True,
                # Synthetic identities are provisioned only in the isolated sandbox.
                email_verified_at=now,
            )
            db.add(user)
            db.flush()
        elif user.email_verified_at is None:
            raise RuntimeError("Existing demo owner must verify their email before seeding.")

        # 2. Demo business (organization)
        biz = Business(
            name=DEMO_BUSINESS_NAME,
            business_type="supermarket",
            timezone="Asia/Kolkata",
        )
        db.add(biz)
        db.flush()

        db.add(BusinessMembership(user_id=user.id, business_id=biz.id, role="owner", is_active=True))
        db.flush()

        # 3. Three retail branches
        stores_data = [
            ("HYD-01", "Banjara Hills Flagship (DEMO)", "Hyderabad", "Telangana", Decimal("17.412600"), Decimal("78.448200"), True),
            ("HYD-02", "Madhapur Express (DEMO)", "Hyderabad", "Telangana", Decimal("17.448600"), Decimal("78.390800"), False),
            ("HYD-03", "Kukatpally Supermart (DEMO)", "Hyderabad", "Telangana", Decimal("17.484900"), Decimal("78.413800"), False),
        ]
        stores = []
        for code, name, city, region, lat, lon, is_primary in stores_data:
            st = Store(
                business_id=biz.id,
                code=code,
                name=name,
                store_type="physical",
                address=f"{name}, Main Road",
                city=city,
                region=region,
                country_code="IN",
                timezone="Asia/Kolkata",
                currency_code="INR",
                latitude=lat,
                longitude=lon,
                is_primary=is_primary,
                is_active=True,
            )
            db.add(st)
            stores.append(st)
        db.flush()

        # 4. 50 products
        prod_batch = _make_batch(db, biz.id, "products", "synthetic_demo_products_50.csv", len(PRODUCTS_SPEC), now)
        prod_map = {}
        for idx, (sku, name, cat, unit, price, cost, lead, base_qty, profile) in enumerate(PRODUCTS_SPEC, start=2):
            reorder = Decimal(str(round(max(4.0, base_qty * (lead + 2)), 0)))
            p = Product(
                business_id=biz.id,
                import_batch_id=prod_batch.id,
                source_row_number=idx,
                sku=sku,
                product_name=name,
                category=cat,
                unit=unit,
                selling_price=Decimal(f"{price:.2f}"),
                cost_price=Decimal(f"{cost:.2f}") if cost is not None else None,
                reorder_level=reorder,
                supplier_lead_time_days=lead,
            )
            db.add(p)
            prod_map[sku] = (p, base_qty, profile)
        db.flush()

        # 5. Pricing history (for elasticity/history visibility)
        price_hist_count = 0
        for sku in ("GRN-001", "DRY-001", "OIL-001", "BEV-001", "SNK-001"):
            p = prod_map[sku][0]
            base_p = float(p.selling_price)
            for step in range(5):
                old_p = round(base_p * (0.94 + step * 0.015), 2)
                new_p = round(base_p * (0.955 + step * 0.015), 2) if step < 4 else base_p
                db.add(PricingHistory(
                    business_id=biz.id,
                    store_id=stores[0].id,
                    sku=sku,
                    old_price=Decimal(f"{old_p:.2f}"),
                    new_price=Decimal(f"{new_p:.2f}"),
                    cost_price=p.cost_price,
                    reason="SYNTHETIC seasonal price adjustment",
                    source="synthetic_demo",
                    effective_from=now - timedelta(days=(5 - step) * 30),
                    changed_by_user_id=user.id,
                ))
                price_hist_count += 1

        # 6. 10 suppliers & 6 purchase orders (2 deliberately overdue)
        suppliers = []
        for s_name, lead, rel in SUPPLIERS_SPEC:
            sup = Supplier(
                business_id=biz.id,
                name=s_name,
                normalized_name=s_name.lower(),
                contact_email=f"orders+{lead}@demo-supplier.example",
                contact_phone="+91-40-55550000",
                default_lead_time_days=lead,
                reliability_score=Decimal(f"{rel:.2f}"),
                notes="SYNTHETIC DEMO supplier record.",
                is_active=True,
            )
            db.add(sup)
            suppliers.append(sup)
        db.flush()

        po_specs = [
            ("PO-DEMO-1001", suppliers[0], stores[0], "received", today - timedelta(days=20), today - timedelta(days=15), [("GRN-001", 80, 405), ("GRN-003", 90, 208)]),
            ("PO-DEMO-1002", suppliers[1], stores[0], "ordered", today - timedelta(days=3), None, [("DRY-001", 120, 56), ("DRY-006", 40, 74)]),  # OVERDUE!
            ("PO-DEMO-1003", suppliers[4], stores[1], "ordered", today - timedelta(days=2), None, [("PRD-002", 100, 26), ("PRD-006", 60, 16)]),  # OVERDUE!
            ("PO-DEMO-1004", suppliers[2], stores[2], "ordered", today + timedelta(days=5), None, [("OIL-001", 50, 128)]),
            ("PO-DEMO-1005", suppliers[3], stores[0], "partially_received", today + timedelta(days=2), None, [("BEV-001", 40, 212)]),
            ("PO-DEMO-1006", suppliers[7], stores[1], "draft", today + timedelta(days=10), None, [("HHD-001", 30, 178)]),
        ]
        for po_num, sup, st, status_val, eta, rcv_date, items in po_specs:
            tot = sum(Decimal(str(q)) * Decimal(str(c)) for _, q, c in items)
            po = PurchaseOrder(
                business_id=biz.id,
                store_id=st.id,
                supplier_id=sup.id,
                po_number=po_num,
                status=status_val,
                expected_delivery_date=eta,
                received_date=rcv_date,
                total_cost=tot,
                currency_code="INR",
                notes="SYNTHETIC DEMO purchase order.",
                created_by_user_id=user.id,
            )
            db.add(po)
            db.flush()
            for sku, qty, cost in items:
                db.add(PurchaseOrderItem(
                    business_id=biz.id,
                    purchase_order_id=po.id,
                    sku=sku,
                    ordered_quantity=Decimal(str(qty)),
                    received_quantity=Decimal(str(qty if status_val == "received" else (qty // 2 if status_val == "partially_received" else 0))),
                    unit_cost=Decimal(f"{cost:.2f}"),
                ))

        # 7. Inventory snapshots (base + 3 branches with batches/expiry/wastage)
        inv_batch = _make_batch(db, biz.id, "inventory", "synthetic_demo_inventory.csv", len(PRODUCTS_SPEC), now)
        store_inv_count = 0
        movement_count = 0
        for idx, (sku, name, cat, unit, price, cost, lead, base_qty, profile) in enumerate(PRODUCTS_SPEC, start=2):
            reorder = Decimal(str(round(max(4.0, base_qty * (lead + 2)), 0)))
            if profile == "oos":
                total_qty = Decimal("0.000")
            elif profile == "risk":
                total_qty = Decimal(str(max(3, round(base_qty * max(0.7, lead * 0.55)))))
            elif profile == "overstock":
                total_qty = Decimal(str(round(base_qty * 145)))
            elif profile == "dead":
                total_qty = Decimal("42.000")
            else:
                total_qty = Decimal(str(round(base_qty * (lead + 12))))

            db.add(InventorySnapshot(
                business_id=biz.id,
                import_batch_id=inv_batch.id,
                source_row_number=idx,
                snapshot_date=today,
                sku=sku,
                quantity_on_hand=total_qty,
                reorder_level=reorder,
                unit_cost=Decimal(f"{cost:.2f}") if cost is not None else None,
            ))

            # Distribute across 3 branches
            shares = [0.45, 0.30, 0.25]
            for s_idx, st in enumerate(stores):
                sqty = (total_qty * Decimal(str(shares[s_idx]))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
                expiry = None
                batch_no = f"B-{sku}-{st.code}"
                wastage = Decimal("0.000")
                if sku in ("DRY-004", "DRY-006") and s_idx == 0:
                    expiry = today + timedelta(days=6)  # near expiry
                    wastage = Decimal("3.000")
                elif sku == "PRD-002" and s_idx == 1:
                    expiry = today - timedelta(days=2)  # expired batch
                    wastage = Decimal("5.000")
                elif sku == "BEV-003" and s_idx == 2:
                    expiry = today + timedelta(days=18)  # near expiry

                db.add(StoreInventorySnapshot(
                    business_id=biz.id,
                    store_id=st.id,
                    sku=sku,
                    snapshot_date=today,
                    quantity_on_hand=sqty,
                    reserved_quantity=Decimal("2.000") if sqty > 5 else Decimal("0.000"),
                    incoming_quantity=Decimal("10.000") if profile == "risk" and s_idx == 0 else Decimal("0.000"),
                    wastage_quantity=wastage,
                    reorder_level=(reorder * Decimal(str(shares[s_idx]))).quantize(Decimal("0.01")),
                    unit_cost=Decimal(f"{cost:.2f}") if cost is not None else None,
                    batch_number=batch_no,
                    lot_number=f"LOT-2026-{idx:02d}",
                    expiry_date=expiry,
                    source="synthetic_demo",
                ))
                store_inv_count += 1

            # Record wastage/purchase movements for notable SKUs
            if sku in ("DRY-004", "DRY-006", "PRD-002", "PRD-004"):
                db.add(InventoryMovement(
                    business_id=biz.id,
                    store_id=stores[0].id,
                    sku=sku,
                    movement_type="expiry" if sku == "PRD-002" else "wastage",
                    quantity_delta=Decimal("-4.000"),
                    unit_cost=Decimal(f"{cost:.2f}") if cost is not None else None,
                    batch_number=f"B-{sku}-OLD",
                    expiry_date=today - timedelta(days=1) if sku == "PRD-002" else today + timedelta(days=5),
                    notes="SYNTHETIC DEMO spoilage/expiry movement",
                    occurred_at=now - timedelta(days=RNG.randint(2, 12)),
                ))
                movement_count += 1
            if idx <= 12:
                db.add(InventoryMovement(
                    business_id=biz.id,
                    store_id=stores[0].id,
                    sku=sku,
                    movement_type="purchase",
                    quantity_delta=Decimal("50.000"),
                    unit_cost=Decimal(f"{cost:.2f}") if cost is not None else None,
                    reference_type="purchase_order",
                    reference_id="PO-DEMO-1001",
                    notes="SYNTHETIC DEMO restock receipt",
                    occurred_at=now - timedelta(days=15),
                ))
                movement_count += 1

        # 8. 100 synthetic customers
        customers = []
        for c_idx in range(1, 101):
            cust = CustomerRecord(
                business_id=biz.id,
                store_id=stores[c_idx % 3].id,
                external_customer_id=f"CUST-DEMO-{c_idx:04d}",
                display_label=f"Demo Customer #{c_idx:03d}",
                email_masked=mask_email(f"customer{c_idx}@demo.example"),
                phone_masked=mask_phone(f"+9198000{c_idx:05d}"),
                consent_status="opted_in" if c_idx % 3 != 0 else "unknown",
            )
            db.add(cust)
            customers.append(cust)
        db.flush()

        # 9. 180 days of historical sales + customer transactions
        sales_rows_buffer = []
        customer_tx_buffer = []
        total_revenue = Decimal("0.00")
        tx_counter = 0
        row_num = 2

        for day_off in range(180, 0, -1):
            sale_date = today - timedelta(days=day_off)
            is_weekend = sale_date.weekday() in (4, 5, 6)
            is_promo_period = (25 <= day_off <= 35) or (110 <= day_off <= 120)
            num_tx_today = RNG.randint(10, 15) if is_weekend else RNG.randint(6, 10)

            for t_i in range(num_tx_today):
                tx_counter += 1
                tx_id = f"TX-DEMO-{sale_date.strftime('%Y%m%d')}-{t_i + 1:03d}"
                hour = RNG.randint(8, 21)
                minute = RNG.randint(0, 59)
                tx_dt = datetime.combine(sale_date, time(hour, minute), tzinfo=timezone.utc)
                store = stores[RNG.choices([0, 1, 2], weights=[0.45, 0.30, 0.25])[0]]

                # Assign customer with varied cohorts / churn patterns
                roll = RNG.random()
                if roll < 0.25:
                    cust = customers[RNG.randint(0, 14)]   # High-value / Loyal VIPs
                elif roll < 0.55:
                    cust = customers[RNG.randint(15, 44)]  # Frequent / Potential repeat
                elif roll < 0.72 and day_off > 60:
                    cust = customers[RNG.randint(45, 64)]  # At-risk / Declining (stopped recently)
                elif roll < 0.85 and day_off > 125:
                    cust = customers[RNG.randint(65, 84)]  # Inactive
                elif day_off <= 25:
                    cust = customers[RNG.randint(85, 99)]  # New customers
                else:
                    cust = customers[RNG.randint(0, 44)]

                # Pick basket items (seed market-basket affinities intentionally)
                basket_skus = set()
                if RNG.random() < 0.45:
                    a, b = RNG.choice(BASKET_AFFINITIES)
                    basket_skus.add(a)
                    basket_skus.add(b)
                extra_n = RNG.randint(1, 3)
                attempts = 0
                while len(basket_skus) < extra_n + (2 if basket_skus else 0) and attempts < 15:
                    attempts += 1
                    sku_cand = RNG.choice(PRODUCTS_SPEC)[0]
                    _, _, prof = prod_map[sku_cand]
                    if prof == "dead" and day_off < 85:
                        continue  # dead stock stops selling for 85+ days
                    if prof == "declining" and day_off < 30 and RNG.random() < 0.72:
                        continue  # declining demand in last 30 days
                    if prof == "oos" and day_off <= 3:
                        continue  # out of stock in last 3 days
                    basket_skus.add(sku_cand)

                tx_gross = Decimal("0.00")
                tx_disc = Decimal("0.00")
                tx_net = Decimal("0.00")
                tx_cost = Decimal("0.00")
                all_costed = True

                for sku in sorted(basket_skus):
                    prod, _, prof = prod_map[sku]
                    qty = Decimal(str(RNG.randint(1, 3) if prof not in ("star",) else RNG.randint(1, 4)))
                    if is_weekend:
                        qty += Decimal("1")
                    unit_price = prod.selling_price
                    gross = unit_price * qty
                    disc_pct = Decimal("0.10") if (is_promo_period and RNG.random() < 0.6) else Decimal("0.00")
                    disc = (gross * disc_pct).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    net = gross - disc

                    sales_rows_buffer.append(SalesLineItem(
                        business_id=biz.id,
                        import_batch_id=None,  # filled after batch creation
                        source_row_number=row_num,
                        transaction_id=tx_id,
                        transaction_date=tx_dt,
                        sku=sku,
                        quantity=qty,
                        unit_price=unit_price,
                        discount_amount=disc,
                        tax_amount=Decimal("0.00"),
                        net_amount=net,
                    ))
                    row_num += 1
                    tx_gross += gross
                    tx_disc += disc
                    tx_net += net
                    total_revenue += net
                    if prod.cost_price is not None:
                        tx_cost += prod.cost_price * qty
                    else:
                        all_costed = False

                if cust.first_seen_at is None or tx_dt < cust.first_seen_at:
                    cust.first_seen_at = tx_dt
                if cust.last_seen_at is None or tx_dt > cust.last_seen_at:
                    cust.last_seen_at = tx_dt

                customer_tx_buffer.append(CustomerTransaction(
                    business_id=biz.id,
                    store_id=store.id,
                    customer_id=cust.id,
                    transaction_id=tx_id,
                    transaction_date=tx_dt,
                    gross_amount=tx_gross,
                    discount_amount=tx_disc,
                    net_amount=tx_net,
                    estimated_cost=tx_cost if all_costed else None,
                    item_count=len(basket_skus),
                    is_return=False,
                    channel=RNG.choice(["in_store", "in_store", "in_store", "online"]),
                ))

        sales_batch = _make_batch(db, biz.id, "sales", "synthetic_demo_sales_180d.csv", len(sales_rows_buffer), now)
        for sr in sales_rows_buffer:
            sr.import_batch_id = sales_batch.id
        db.add_all(sales_rows_buffer)
        db.add_all(customer_tx_buffer)

        # 10. Sales coverage declaration for the 180-day synthetic window
        db.add(SalesCoverageDeclaration(
            business_id=biz.id,
            start_date=today - timedelta(days=180),
            end_date=today - timedelta(days=1),
            business_timezone="Asia/Kolkata",
            declaration_note="SYNTHETIC DEMO 180-day history generated by seed_dajis_v2_demo.py.",
            declared_by_user_id=user.id,
        ))

        # 11. Product availability evidence (28 days for 6 key SKUs)
        avail_batch = _make_batch(db, biz.id, "availability", "synthetic_demo_availability_28d.csv", 168, now)
        av_row = 2
        for sku in ("GRN-001", "DRY-001", "GRN-007", "BEV-004", "PRD-006", "OIL-001"):
            for d_off in range(28, 0, -1):
                av_date = today - timedelta(days=d_off)
                is_oos_day = (sku in ("GRN-007", "BEV-004", "PRD-006") and d_off <= 3) or (sku == "DRY-001" and d_off in (9, 17))
                db.add(ProductAvailability(
                    business_id=biz.id,
                    import_batch_id=avail_batch.id,
                    source_row_number=av_row,
                    availability_date=av_date,
                    sku=sku,
                    observed_minutes=600,
                    available_minutes=0 if is_oos_day else 600,
                    observation_complete=True,
                    source_note="SYNTHETIC DEMO availability evidence",
                ))
                av_row += 1

        # 12. 60 customer feedback reviews
        fb_batch = _make_batch(db, biz.id, "feedback", "synthetic_demo_feedback_60.csv", 60, now)
        for i in range(60):
            rating, text, chan = FEEDBACK_TEMPLATES[i % len(FEEDBACK_TEMPLATES)]
            db.add(CustomerFeedback(
                business_id=biz.id,
                import_batch_id=fb_batch.id,
                source_row_number=i + 2,
                feedback_id=f"FB-DEMO-{i+1:04d}",
                submitted_at=now - timedelta(days=RNG.randint(1, 90)),
                rating=rating,
                review_text=f"{text} [SYNTHETIC DEMO #{i+1}]",
                channel=chan,
            ))

        # 13. Clearly labelled SIMULATED competitor discovery & market observations
        src_sim = MarketDataSource(
            business_id=biz.id,
            name="SYNTHETIC DEMO Competitor Feed (Simulated)",
            normalized_name="synthetic demo competitor feed simulated",
            source_type="manual",
            attribution_text="SIMULATED DATA FOR TESTING ONLY — NOT REAL MARKET PRICES",
            is_active=True,
            created_by_user_id=user.id,
        )
        db.add(src_sim)
        db.flush()

        comp_specs = [
            ("Demo FreshMart [SIMULATED]", "nearby_physical", "approved", Decimal("17.419000"), Decimal("78.441000"), "https://freshmart-demo.example"),
            ("Demo MetroGrocer [SIMULATED]", "local_chain", "approved", Decimal("17.452000"), Decimal("78.396000"), "https://metrogrocer-demo.example"),
            ("Demo QuickCart Online [SIMULATED]", "online_retailer", "approved", None, None, "https://quickcart-demo.example"),
            ("Demo ValueBazaar [SIMULATED]", "nearby_physical", "discovered", Decimal("17.479000"), Decimal("78.420000"), None),
            ("Demo Unrelated Mall [SIMULATED]", "marketplace", "rejected", Decimal("17.400000"), Decimal("78.480000"), None),
        ]
        approved_comps = []
        for c_name, channel, status_val, lat, lon, url in comp_specs:
            norm = c_name.lower()
            promoted_id = None
            if status_val == "approved":
                mc = MarketCompetitor(
                    business_id=biz.id,
                    name=c_name,
                    normalized_name=norm,
                    website_url=url,
                    city="Hyderabad",
                    region="Telangana",
                    country_code="IN",
                    notes="SIMULATED DEMO competitor — not real market data.",
                    is_active=True,
                    created_by_user_id=user.id,
                )
                db.add(mc)
                db.flush()
                promoted_id = mc.id
                approved_comps.append(mc)

            db.add(CompetitorCandidate(
                business_id=biz.id,
                name=c_name,
                normalized_name=norm,
                dedupe_fingerprint=hashlib.sha256(f"{biz.id}:{norm}".encode()).hexdigest()[:48],
                business_type="supermarket" if channel != "online_retailer" else "online_grocery",
                discovery_channel=channel,
                address="Simulated Test Location, Hyderabad" if lat else "Online Only (SIMULATED)",
                city="Hyderabad",
                region="Telangana",
                country_code="IN",
                latitude=lat,
                longitude=lon,
                website_url=url,
                product_categories=["groceries", "dairy", "staples"],
                source_name="SYNTHETIC DEMO SEED",
                verification_status=status_val,
                confidence_score=Decimal("0.90" if status_val == "approved" else "0.60"),
                confidence_label="high" if status_val == "approved" else "medium",
                promoted_competitor_id=promoted_id,
                reviewed_by_user_id=user.id if status_val in ("approved", "rejected") else None,
                reviewed_at=now if status_val in ("approved", "rejected") else None,
                review_note="SIMULATED DEMO candidate",
            ))

        match_specs = [
            (approved_comps[0], "GRN-001", "Basmati Rice 5kg", "exact", Decimal("100.00"), Decimal("465.00"), True, "Festive Deal (SIMULATED)"),
            (approved_comps[0], "DRY-001", "Fresh Whole Milk 1L", "exact", Decimal("100.00"), Decimal("60.00"), False, None),
            (approved_comps[1], "OIL-001", "Sunflower Cooking Oil 1L", "high_confidence_probable", Decimal("82.50"), Decimal("149.00"), True, "Weekend Offer (SIMULATED)"),
            (approved_comps[1], "BEV-001", "Assam Gold Tea 500g", "exact", Decimal("100.00"), Decimal("295.00"), False, None),
            (approved_comps[2], "GRN-003", "Whole Wheat Atta 5kg Pack", "high_confidence_probable", Decimal("86.00"), Decimal("239.00"), False, None),
            (approved_comps[2], "SNK-001", "Potato Chips Salted 100g", "low_confidence_probable", Decimal("54.00"), Decimal("36.00"), False, None),
        ]
        for mc, sku, comp_pname, mcls, mscore, obs_price, is_promo, promo_txt in match_specs:
            db.add(CompetitorProductMatch(
                business_id=biz.id,
                competitor_id=mc.id,
                local_sku=sku,
                competitor_sku=f"SIM-{sku}",
                competitor_product_name=comp_pname,
                package_size="matched" if mcls != "low_confidence_probable" else None,
                match_classification=mcls,
                match_score=mscore,
                match_reasons_json=["synthetic_demo_match"],
                observed_price=obs_price,
                currency_code="INR",
                in_stock=True,
                is_promotion=is_promo,
                promotion_text=promo_txt,
                source_name="SYNTHETIC DEMO — NOT REAL MARKET DATA",
                observed_at=now - timedelta(hours=12),
            ))
            # Also seed v1 CompetitorProductMapping + verified MarketObservation so v1 Market Analytics & Decision Hub work!
            mapping = CompetitorProductMapping(
                business_id=biz.id,
                competitor_id=mc.id,
                local_sku=sku,
                competitor_sku=f"SIM-{sku}",
                competitor_product_name=comp_pname,
                match_method="exact_sku" if mcls == "exact" else "normalized_name",
                notes="SYNTHETIC DEMO mapping",
                created_by_user_id=user.id,
            )
            db.add(mapping)
            db.flush()
            db.add(MarketObservation(
                business_id=biz.id,
                competitor_id=mc.id,
                source_id=src_sim.id,
                mapping_id=mapping.id,
                observed_at=now - timedelta(hours=12),
                observed_price=obs_price,
                currency_code="INR",
                price_unit=prod_map[sku][0].unit,
                is_promotion=is_promo,
                promotion_description=promo_txt,
                notes="SYNTHETIC DEMO observation — simulated for testing only.",
                verification_status="verified",
                verified_by_user_id=user.id,
                verified_at=now - timedelta(hours=11),
                created_by_user_id=user.id,
            ))

        db.commit()

        summary = {
            "business_id": str(biz.id),
            "business_name": biz.name,
            "demo_email": DEMO_EMAIL,
            "stores": len(stores),
            "products": len(PRODUCTS_SPEC),
            "suppliers": len(suppliers),
            "purchase_orders": len(po_specs),
            "inventory_snapshots": len(PRODUCTS_SPEC),
            "store_inventory_snapshots": store_inv_count,
            "inventory_movements": movement_count,
            "customers": len(customers),
            "customer_transactions": len(customer_tx_buffer),
            "sales_line_items": len(sales_rows_buffer),
            "total_transactions": tx_counter,
            "total_revenue_inr": str(total_revenue),
            "average_order_value_inr": str((total_revenue / tx_counter).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "pricing_history": price_hist_count,
            "feedback_reviews": 60,
            "availability_rows": 168,
            "competitor_candidates": len(comp_specs),
            "competitor_matches_and_observations": len(match_specs),
        }
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
