import csv
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select

from app.db.models import Business, Product
from app.db.session import SessionLocal

BUSINESS_NAME = "DAJIS Forecast Demo"
START_DATE = date(2026, 11, 20)
DAYS = 28
OBSERVED_MINUTES = 600

OUTPUT = (
    Path(__file__).resolve().parents[2]
    / "datasets"
    / "synthetic_demo_availability_28_days.csv"
)

with SessionLocal() as db:
    businesses = list(
        db.scalars(
            select(Business).where(Business.name == BUSINESS_NAME)
        ).all()
    )

    if len(businesses) != 1:
        raise SystemExit(
            f"Expected exactly one demo business; found {len(businesses)}."
        )

    products = list(
        db.scalars(
            select(Product)
            .where(Product.business_id == businesses[0].id)
            .order_by(Product.sku)
        ).all()
    )

    if len(products) != 3:
        raise SystemExit(f"Expected 3 products; found {len(products)}.")

if OUTPUT.exists():
    raise SystemExit(f"File already exists; not overwriting: {OUTPUT}")

scenarios = {
    0: {
        5: (0, True),
        10: (360, True),
        18: (0, True),
        22: (240, True),
        24: (0, False),
    },
    1: {
        7: (0, True),
        14: (420, True),
        20: (300, False),
    },
    2: {
        12: (300, True),
    },
}

rows = []

for product_index, product in enumerate(products):
    for day_index in range(DAYS):
        observed_date = START_DATE + timedelta(days=day_index)
        available, complete = scenarios[product_index].get(
            day_index, (OBSERVED_MINUTES, True)
        )

        rows.append({
            "availability_date": observed_date.isoformat(),
            "sku": product.sku,
            "observed_minutes": OBSERVED_MINUTES,
            "available_minutes": available,
            "observation_complete": str(complete).lower(),
            "source_note": "Synthetic test evidence for DAJIS validation.",
        })

OUTPUT.parent.mkdir(parents=True, exist_ok=True)

with OUTPUT.open("w", newline="", encoding="utf-8") as file:
    writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)

print("CSV GENERATED SUCCESSFULLY")
print(f"Products: {len(products)}")
for product in products:
    print(f"  {product.sku} - {product.product_name}")
print(f"Rows: {len(rows)}")
print(f"Date range: 2026-11-20 to 2026-12-17")
print(f"File: {OUTPUT}")
