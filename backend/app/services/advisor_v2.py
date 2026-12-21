"""Upgrade 4 — AI Business Advisor 2.0.

Executes real multi-step cross-module reasoning via the collaboration engine,
returns the mandatory 8-part evidence-backed decision answer, supports optional
price-change what-if queries, and remains fully functional without any paid LLM.
"""

import re
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Product
from app.services.collaboration_engine import execute_collaboration_run, get_collaboration_run_detail
from app.services.pricing_intelligence import simulate_pricing_scenario


def ask_advisor_v2(
    db: Session,
    *,
    business_id: uuid.UUID,
    user_id: uuid.UUID | None,
    question: str,
    user_role: str = "owner",
    sku_hint: str | None = None,
) -> dict[str, Any]:
    """Answer any natural-language retail business question using verified backend intelligence."""
    q = question.strip()
    scenario_result = None

    # Detect price what-if questions like "increase price by 5%"
    pct_match = re.search(r"(increase|raise|decrease|lower|cut|drop)\b.*?(\d+(?:\.\d+)?)\s*%", q.lower())
    if pct_match and any(w in q.lower() for w in ("price", "pricing")):
        direction = 1.0 if pct_match.group(1) in ("increase", "raise") else -1.0
        pct = float(pct_match.group(2)) * direction
        target_product = None
        if sku_hint:
            target_product = db.execute(
                select(Product).where(Product.business_id == business_id, Product.sku == sku_hint)
            ).scalar_one_or_none()
        if target_product is None:
            products = db.execute(select(Product).where(Product.business_id == business_id)).scalars().all()
            for p in products:
                if p.sku.lower() in q.lower() or p.product_name.lower() in q.lower():
                    target_product = p
                    break
            if target_product is None and products:
                target_product = products[0]
        if target_product is not None and Decimal(target_product.selling_price) > 0:
            proposed = Decimal(target_product.selling_price) * Decimal(str(1.0 + pct / 100.0))
            scenario_result = simulate_pricing_scenario(
                db,
                business_id=business_id,
                user_id=user_id,
                sku=target_product.sku,
                proposed_price=proposed,
                save=False,
            )

    run = execute_collaboration_run(
        db,
        business_id=business_id,
        user_id=user_id,
        question=q,
        user_role=user_role,
    )
    detail = get_collaboration_run_detail(db, business_id=business_id, run_id=run.id)

    return {
        "run_id": detail["id"],
        "question": q,
        "intent": detail["intent"],
        "unified_answer": detail["unified_answer"],
        "structured_answer": detail["structured_answer"],
        "conflicts": detail["conflicts"],
        "pricing_scenario": scenario_result,
        "specialists_used": [
            {"key": t["specialist_key"], "name": t["specialist_name"], "status": t["status"], "duration_ms": t["duration_ms"]}
            for t in detail["tasks"]
        ],
        "confidence_label": detail["confidence_label"],
        "data_limitations": detail["data_limitations"],
        "provider": "dajis_deterministic_collaboration_v2",
    }
