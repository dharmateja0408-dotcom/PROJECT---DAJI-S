from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

from app.services.advanced_forecasting import availability_evidence
from app.services.inventory_intelligence_v2 import order_quantity
from app.services.monitoring_worker import WORKER_STATE, get_monitoring_status
from app.services.reporting_window import completed_day_window
from app.services.specialists import _run_predictive


def test_only_complete_observations_confirm_stockouts():
    def observation(complete, available):
        return SimpleNamespace(observation_complete=complete, available_minutes=available, observed_minutes=1440)

    assert availability_evidence([])["status"] == "no_availability_evidence"
    assert availability_evidence([observation(False, 0)])["status"] == "incomplete_observation"
    result = availability_evidence([observation(False, 0), observation(True, 0),
                                    observation(True, 800), observation(True, 1440)])
    assert result["stockout_days_observed"] == 1
    assert result["partial_stockout_days"] == 1
    assert result["incomplete_observation_days"] == 1


def test_replenishment_rounds_only_discrete_units():
    assert order_quantity(Decimal("2.001"), "each") == Decimal("3")
    assert order_quantity(Decimal("2.125"), "kg") == Decimal("2.125")
    assert order_quantity(Decimal("2.125"), "litre") == Decimal("2.125")
    assert order_quantity(Decimal("-1"), "pcs") == 0


def test_completed_days_use_business_timezone_and_dst():
    start, end = completed_day_window("America/New_York", 1, datetime(2026, 3, 9, 12, tzinfo=UTC))
    assert start == datetime(2026, 3, 8, 5, tzinfo=UTC)
    assert end == datetime(2026, 3, 9, 4, tzinfo=UTC)


def test_stopped_or_failed_worker_is_never_healthy(monkeypatch):
    monkeypatch.setitem(WORKER_STATE, "running", False)
    assert get_monitoring_status()["healthy"] is False
    monkeypatch.setitem(WORKER_STATE, "running", True)
    monkeypatch.setitem(WORKER_STATE, "last_heartbeat_at", datetime.now(UTC).isoformat())
    monkeypatch.setitem(WORKER_STATE, "last_cycle_status", "failed")
    assert get_monitoring_status()["healthy"] is False
    monkeypatch.setitem(WORKER_STATE, "last_cycle_status", "completed")
    assert get_monitoring_status()["healthy"] is True


def test_predictive_specialist_reports_blocked_readiness(monkeypatch):
    monkeypatch.setattr("app.services.specialists.get_advanced_forecast_report",
                        lambda *args, **kwargs: {"status": "insufficient_data", "limitations": ["Coverage incomplete"]})
    result = _run_predictive(None, None, SimpleNamespace(timezone="Asia/Kolkata"), {})
    assert result["flags"] == ["forecast_insufficient_data"]
    assert result["limitations"] == ["Coverage incomplete"]
