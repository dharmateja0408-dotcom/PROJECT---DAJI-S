"""Comprehensive automated tests for DAJIS 2.0 core intelligence engines."""

from datetime import date, timedelta
from decimal import Decimal
import hashlib
import hmac
import pytest

from app.core.security_utils import (
    mask_email,
    mask_phone,
    seal_credentials,
    unseal_credentials,
    verify_webhook_signature,
)
from app.db.models import Product
from app.services.advanced_forecasting import run_model_selection_forecast
from app.services.alerts_engine import DEFAULT_ALERT_RULES
from app.services.collaboration_engine import _detect_conflicts, classify_intent_and_plan
from app.services.competitor_discovery import (
    _compute_verification_score,
    _fingerprint,
    match_competitor_product,
)
from app.services.customer_intelligence_v2 import _classify_segment
from app.services.integrations.registry import get_connector, list_connectors
from app.services.specialists import list_specialists
from app.services.voice_service import detect_language


def test_credential_sealing_roundtrip_and_tamper_detection():
    secret_data = {"api_key": "sk_live_1234567890", "location_id": "LOC-42"}
    token, hint = seal_credentials(secret_data)
    assert token.startswith("v2:")
    assert "sk_live_1234567890" not in token
    assert "7890" in hint
    assert unseal_credentials(token) == secret_data

    # Tampering must fail integrity check
    tampered = token[:-4] + ("AAAA" if token[-4:] != "AAAA" else "BBBB")
    with pytest.raises(ValueError):
        unseal_credentials(tampered)


def test_webhook_hmac_verification():
    body = b'{"event":"sale","qty":2}'
    secret = "my-webhook-secret"
    sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(body, secret, f"sha256={sig}") is True
    assert verify_webhook_signature(body, secret, sig) is True
    assert verify_webhook_signature(body, secret, "bad-signature") is False
    assert verify_webhook_signature(body, secret, None) is False


def test_pii_masking():
    assert mask_email("owner@dajisretail.com") == "ow***@dajisretail.com"
    assert mask_email("a@b.com") == "a*@b.com"
    assert mask_email(None) is None
    assert mask_phone("+91 98765 43210") == "********3210"
    assert mask_phone("12") == "****"


def test_connector_registry_integrity():
    all_conns = list_connectors()
    assert len(all_conns) >= 10
    assert get_connector("csv_excel_upload")["requires_external_credentials"] is False
    assert get_connector("square_pos")["is_commercial"] is True
    pos_only = list_connectors(category="pos")
    assert len(pos_only) >= 1
    assert all(c["category"] == "pos" for c in pos_only)


def test_advanced_forecasting_model_selection_and_insufficiency_guard():
    # Insufficient history guard must refuse to invent forecasts
    short = run_model_selection_forecast([100.0] * 5, [date(2026, 1, 1) + timedelta(days=i) for i in range(5)])
    assert short["status"] == "insufficient_data"
    assert short["selected_model"] is None
    assert short["forecast"] == []

    # 35 days with clear weekly seasonality
    start = date(2026, 1, 1)
    dates = [start + timedelta(days=i) for i in range(35)]
    vals = [100.0 + (40.0 if i % 7 in (5, 6) else 0.0) + i * 0.5 for i in range(35)]
    res = run_model_selection_forecast(vals, dates, horizon_days=14, granularity="daily")
    assert res["status"] == "ok"
    assert res["selected_model"] is not None
    assert len(res["model_comparison"]) >= 5
    assert len(res["forecast"]) == 14
    assert all(pt["lower_95"] <= pt["predicted"] <= pt["upper_95"] for pt in res["forecast"])

    # Weekly rollup
    weekly = run_model_selection_forecast(vals, dates, horizon_days=14, granularity="weekly")
    assert len(weekly["forecast"]) == 2


def test_competitor_product_matching_classifications():
    prod = Product(sku="MILK-1L", product_name="Fresh Whole Milk 1L", selling_price=Decimal("60.00"))

    # Exact SKU match
    cls, score, reasons = match_competitor_product(prod, competitor_product_name="Dairy Milk", competitor_sku="MILK-1L")
    assert cls == "exact" and score == 100.0

    # Exact GTIN match
    cls, score, _ = match_competitor_product(prod, competitor_product_name="Any Name", gtin_ean_upc="MILK-1L")
    assert cls == "exact" and score == 100.0

    # High confidence name + size match
    cls, score, _ = match_competitor_product(prod, competitor_product_name="Fresh Whole Milk 1L", package_size="1L")
    assert cls in ("exact", "high_confidence_probable") and score >= 68.0

    # Size mismatch penalty prevents false match
    cls_bad, score_bad, reasons_bad = match_competitor_product(prod, competitor_product_name="Fresh Whole Milk 500ml", package_size="500ml")
    assert "package_size_mismatch_penalty" in reasons_bad
    assert score_bad < score

    # Completely unrelated item -> unmatched
    cls_none, _, _ = match_competitor_product(prod, competitor_product_name="Stainless Steel Cooking Pan")
    assert cls_none == "unmatched"


def test_competitor_verification_and_dedupe_fingerprint():
    fp1 = _fingerprint("Reliance Fresh", "Hyderabad", "https://example.com", "nearby_physical")
    fp2 = _fingerprint("reliance   fresh!", "hyderabad", "https://example.com", "nearby_physical")
    assert fp1 == fp2

    score, reasons = _compute_verification_score({
        "name": "Store A",
        "address": "123 Road",
        "website_url": "https://a.example",
        "product_categories": ["grocery"],
        "source_url": "https://osm.org/1",
    })
    assert score >= 0.85
    assert "location_verified" in reasons


def test_customer_rfm_segmentation():
    assert _classify_segment(5, 1, 2, 5, 1) == "new"
    assert _classify_segment(1, 2, 2, 180, 2) == "inactive"
    assert _classify_segment(5, 4, 5, 4, 12) == "high_value"
    assert _classify_segment(2, 5, 3, 55, 10) == "at_risk"


def test_multilingual_voice_language_detection():
    assert detect_language("How are my sales today?", "auto") == "en"
    assert detect_language("నా అమ్మకాలు ఎలా ఉన్నాయి?", "auto") == "te"
    assert detect_language("मेरी बिक्री कैसी है?", "auto") == "hi"
    assert detect_language("Hello", "te") == "te"


def test_collaboration_specialists_plan_and_conflicts():
    specs = list_specialists()
    assert len(specs) == 9
    intent, plan = classify_intent_and_plan("Why is my profit decreasing?")
    assert intent == "profitability_diagnosis"
    keys = [p["specialist_key"] for p in plan]
    assert "data_quality" in keys and "sales" in keys and "financial" in keys and "pricing" in keys and "advisory" in keys
    assert keys[-1] == "advisory"

    conflicts = _detect_conflicts({
        "sales": {"flags": ["sales_growing"]},
        "inventory": {"flags": ["inventory_stockout_risk"]},
        "pricing": {"flags": ["low_margin_detected"]},
        "market": {"flags": ["competitor_price_pressure"]},
    })
    assert len(conflicts) == 2
    assert {c["type"] for c in conflicts} == {"growth_vs_supply_risk", "margin_vs_competitiveness"}


def test_default_alert_rules_cover_core_categories():
    cats = {r["category"] for r in DEFAULT_ALERT_RULES}
    expected = {"sales_decline", "stockout_risk", "dead_stock", "expiry_risk", "margin_reduction", "competitor_price_change", "supplier_delay", "customer_retention", "integration_failure", "data_quality"}
    assert expected.issubset(cats)
