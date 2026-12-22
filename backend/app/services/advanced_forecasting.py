"""Upgrade 3 — Advanced AI Retail Forecasting & Model-Selection Engine.

Supports multiple transparent statistical/ML forecasting techniques:
  - moving_average_7
  - seasonal_naive_7
  - exponential_smoothing (Simple Exponential Smoothing, tuned alpha)
  - holt_linear_trend (Double Exponential Smoothing)
  - linear_trend_regression (OLS trend + day-of-week seasonality)
  - ar1_autoregressive (ARIMA(1,0,0)-style mean-reverting forecast)
  - performance_weighted_ensemble (inverse-MAE blend of top candidates)

Performs rolling-origin backtesting, computes MAE/RMSE/MAPE/WAPE, outputs
empirical prediction intervals, distinguishes stockout-affected days when
ProductAvailability evidence exists, and refuses to invent forecasts when
historical data is insufficient.
"""

import math
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app.db.models import Product, ProductAvailability, SalesLineItem
from app.services.predictive_readiness import get_predictive_readiness
from app.services.reporting_window import completed_day_window

MIN_HISTORY_DAYS = 14
DEFAULT_BACKTEST_DAYS = 7


def availability_evidence(rows) -> dict:
    complete = [row for row in rows if row.observation_complete is True]
    return {
        "status": "no_availability_evidence" if not rows else "observed" if complete else "incomplete_observation",
        "stockout_days_observed": sum(row.available_minutes == 0 for row in complete),
        "partial_stockout_days": sum(0 < row.available_minutes < row.observed_minutes for row in complete),
        "incomplete_observation_days": len(rows) - len(complete),
    }


def _mean(vals: list[float]) -> float:
    return sum(vals) / len(vals) if vals else 0.0


def _std(vals: list[float]) -> float:
    if len(vals) < 2:
        return 0.0
    m = _mean(vals)
    return math.sqrt(sum((x - m) ** 2 for x in vals) / (len(vals) - 1))


def _metrics(actual: list[float], pred: list[float]) -> dict:
    n = len(actual)
    if n == 0:
        return {"mae": None, "rmse": None, "mape_pct": None, "wape_pct": None}
    abs_err = [abs(a - p) for a, p in zip(actual, pred)]
    sq_err = [(a - p) ** 2 for a, p in zip(actual, pred)]
    mae = sum(abs_err) / n
    rmse = math.sqrt(sum(sq_err) / n)
    total_actual = sum(actual)
    wape = (sum(abs_err) * 100.0 / total_actual) if total_actual > 0 else None
    nz = [(a, p) for a, p in zip(actual, pred) if a > 0]
    mape = (sum(abs(a - p) / a for a, p in nz) * 100.0 / len(nz)) if nz else None
    return {
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "mape_pct": round(mape, 2) if mape is not None else None,
        "wape_pct": round(wape, 2) if wape is not None else None,
    }


def _forecast_moving_average(history: list[float], horizon: int, window: int = 7) -> list[float]:
    w = min(window, len(history))
    val = _mean(history[-w:])
    return [max(0.0, val)] * horizon


def _forecast_seasonal_naive(history: list[float], horizon: int, period: int = 7) -> list[float]:
    if len(history) < period:
        return _forecast_moving_average(history, horizon, len(history))
    return [max(0.0, history[-period + (i % period)]) for i in range(horizon)]


def _forecast_ses(history: list[float], horizon: int, alpha: float = 0.35) -> list[float]:
    level = history[0]
    for y in history[1:]:
        level = alpha * y + (1.0 - alpha) * level
    return [max(0.0, level)] * horizon


def _forecast_holt(history: list[float], horizon: int, alpha: float = 0.35, beta: float = 0.12) -> list[float]:
    if len(history) < 3:
        return _forecast_ses(history, horizon, alpha)
    level = history[0]
    trend = history[1] - history[0]
    for y in history[1:]:
        prev_level = level
        level = alpha * y + (1.0 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1.0 - beta) * trend
    return [max(0.0, level + trend * (h + 1) * 0.85) for h in range(horizon)]  # damped trend


def _forecast_linear_seasonal(history: list[float], horizon: int) -> list[float]:
    n = len(history)
    if n < 14:
        return _forecast_holt(history, horizon)
    xs = list(range(n))
    mx = _mean(xs)
    my = _mean(history)
    denom = sum((x - mx) ** 2 for x in xs) or 1.0
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, history)) / denom
    intercept = my - slope * mx
    # Compute multiplicative-free additive day-of-week residuals
    dow_res: dict[int, list[float]] = {d: [] for d in range(7)}
    for i, y in enumerate(history):
        dow_res[i % 7].append(y - (intercept + slope * i))
    dow_adj = {d: _mean(vals) for d, vals in dow_res.items()}
    preds = []
    for h in range(horizon):
        idx = n + h
        preds.append(max(0.0, intercept + slope * idx + dow_adj.get(idx % 7, 0.0)))
    return preds


def _forecast_ar1(history: list[float], horizon: int) -> list[float]:
    if len(history) < 10:
        return _forecast_ses(history, horizon)
    m = _mean(history)
    num = sum((history[i] - m) * (history[i - 1] - m) for i in range(1, len(history)))
    den = sum((history[i - 1] - m) ** 2 for i in range(1, len(history))) or 1.0
    phi = max(-0.85, min(0.85, num / den))
    last = history[-1]
    preds = []
    for _ in range(horizon):
        last = m + phi * (last - m)
        preds.append(max(0.0, last))
    return preds


MODEL_FNS = {
    "moving_average_7": _forecast_moving_average,
    "seasonal_naive_7": _forecast_seasonal_naive,
    "exponential_smoothing": _forecast_ses,
    "holt_linear_trend": _forecast_holt,
    "linear_trend_regression": _forecast_linear_seasonal,
    "ar1_autoregressive": _forecast_ar1,
}


def run_model_selection_forecast(
    values: list[float],
    dates: list[date],
    *,
    horizon_days: int = 14,
    granularity: str = "daily",
    metric_label: str = "revenue",
) -> dict:
    """Evaluate all candidate models via backtesting and select the best performer."""
    n = len(values)
    if n < MIN_HISTORY_DAYS:
        return {
            "status": "insufficient_data",
            "metric": metric_label,
            "granularity": granularity,
            "history_days": n,
            "minimum_required_days": MIN_HISTORY_DAYS,
            "selected_model": None,
            "model_comparison": [],
            "backtest": None,
            "forecast": [],
            "confidence_quality": "unavailable",
            "limitations": [
                f"Only {n} historical daily observations available; at least {MIN_HISTORY_DAYS} are required to run validated forecasting."
            ],
        }

    bt_days = min(DEFAULT_BACKTEST_DAYS, max(3, n // 4))
    train = values[:-bt_days]
    actual = values[-bt_days:]
    bt_dates = [d.isoformat() for d in dates[-bt_days:]]

    candidates: dict[str, dict] = {}
    bt_preds_map: dict[str, list[float]] = {}

    for name, fn in MODEL_FNS.items():
        if name == "seasonal_naive_7" and len(train) < 7:
            continue
        if name == "linear_trend_regression" and len(train) < 14:
            continue
        bt_pred = fn(train, bt_days)
        m = _metrics(actual, bt_pred)
        candidates[name] = m
        bt_preds_map[name] = [round(p, 2) for p in bt_pred]

    # Build performance-weighted ensemble from top 3 models
    ranked = sorted(candidates.items(), key=lambda kv: kv[1]["mae"] if kv[1]["mae"] is not None else float("inf"))
    top3 = ranked[:3]
    weights: dict[str, float] = {}
    if top3:
        inv_scores = {k: 1.0 / (max(v["mae"], 0.001)) for k, v in top3}
        total_inv = sum(inv_scores.values()) or 1.0
        weights = {k: v / total_inv for k, v in inv_scores.items()}
        ens_bt = [
            sum(weights[k] * bt_preds_map[k][i] for k in weights)
            for i in range(bt_days)
        ]
        candidates["performance_weighted_ensemble"] = _metrics(actual, ens_bt)
        bt_preds_map["performance_weighted_ensemble"] = [round(p, 2) for p in ens_bt]

    ranked_all = sorted(candidates.items(), key=lambda kv: kv[1]["mae"] if kv[1]["mae"] is not None else float("inf"))
    selected_model = ranked_all[0][0]
    selected_metrics = ranked_all[0][1]

    # Fit on full history for future horizon
    if selected_model == "performance_weighted_ensemble":
        future_parts = {k: MODEL_FNS[k](values, horizon_days) for k in weights}
        future = [sum(weights[k] * future_parts[k][h] for k in weights) for h in range(horizon_days)]
    else:
        future = MODEL_FNS[selected_model](values, horizon_days)

    # Empirical residual uncertainty for 95% & 80% intervals
    bt_selected = bt_preds_map[selected_model]
    residuals = [a - p for a, p in zip(actual, bt_selected)]
    resid_std = _std(residuals) if len(residuals) >= 2 else (abs(selected_metrics["mae"] or 0.0) * 1.25)

    last_date = dates[-1]
    forecast_points: list[dict] = []
    for h, point in enumerate(future, start=1):
        f_date = last_date + timedelta(days=h)
        spread_scale = math.sqrt(1.0 + 0.08 * h)
        half_95 = 1.96 * resid_std * spread_scale
        half_80 = 1.28 * resid_std * spread_scale
        forecast_points.append({
            "date": f_date.isoformat(),
            "predicted": round(point, 2),
            "lower_80": round(max(0.0, point - half_80), 2),
            "upper_80": round(point + half_80, 2),
            "lower_95": round(max(0.0, point - half_95), 2),
            "upper_95": round(point + half_95, 2),
        })

    # Optional rollup for weekly / monthly view
    if granularity == "weekly":
        rolled = []
        for idx in range(0, len(forecast_points), 7):
            chunk = forecast_points[idx:idx + 7]
            rolled.append({
                "date": f"{chunk[0]['date']} to {chunk[-1]['date']}",
                "predicted": round(sum(c["predicted"] for c in chunk), 2),
                "lower_80": round(sum(c["lower_80"] for c in chunk), 2),
                "upper_80": round(sum(c["upper_80"] for c in chunk), 2),
                "lower_95": round(sum(c["lower_95"] for c in chunk), 2),
                "upper_95": round(sum(c["upper_95"] for c in chunk), 2),
            })
        forecast_output = rolled
    elif granularity == "monthly":
        by_month: dict[str, list[dict]] = {}
        for pt in forecast_points:
            key = pt["date"][:7]
            by_month.setdefault(key, []).append(pt)
        forecast_output = [
            {
                "date": m,
                "predicted": round(sum(c["predicted"] for c in pts), 2),
                "lower_80": round(sum(c["lower_80"] for c in pts), 2),
                "upper_80": round(sum(c["upper_80"] for c in pts), 2),
                "lower_95": round(sum(c["lower_95"] for c in pts), 2),
                "upper_95": round(sum(c["upper_95"] for c in pts), 2),
            }
            for m, pts in sorted(by_month.items())
        ]
    else:
        forecast_output = forecast_points

    wape = selected_metrics["wape_pct"]
    if wape is None:
        quality = "unknown"
    elif wape <= 15:
        quality = "high"
    elif wape <= 30:
        quality = "medium"
    else:
        quality = "low"

    limitations = [
        "Forecasts extrapolate historical patterns and are not guaranteed outcomes.",
        "Price-elasticity and external holiday effects are only reflected when present in historical observations.",
        "Prediction bands are approximate residual-based estimates, not calibrated coverage guarantees.",
    ]
    if granularity in ("weekly", "monthly"):
        limitations.append(
            "Period bands sum daily bounds and are not calibrated prediction intervals for the period total."
        )
    if n < 28:
        limitations.append(f"History has {n} days (<28 days); weekly seasonality confidence is limited.")

    return {
        "status": "ok",
        "metric": metric_label,
        "granularity": granularity,
        "history_days": n,
        "historical_period": {"start_date": dates[0].isoformat(), "end_date": dates[-1].isoformat()},
        "horizon_days": horizon_days,
        "selected_model": selected_model,
        "ensemble_weights": {k: round(v, 3) for k, v in weights.items()} if selected_model == "performance_weighted_ensemble" else None,
        "error_metrics": selected_metrics,
        "confidence_quality": quality,
        "model_comparison": [
            {"model": name, **metrics}
            for name, metrics in ranked_all
        ],
        "backtest": {
            "days": bt_days,
            "series": [
                {"date": bt_dates[i], "actual": round(actual[i], 2), "predicted": bt_selected[i]}
                for i in range(bt_days)
            ],
        },
        "forecast": forecast_output,
        "total_predicted": round(sum(p["predicted"] for p in forecast_points), 2),
        "uncertainty_explanation": (
            f"Prediction intervals are derived from empirical backtest residual std dev ({resid_std:.2f}) "
            "widened proportionally with forecast horizon."
        ),
        "limitations": limitations,
    }


def get_advanced_forecast_report(
    db: Session,
    *,
    business_id: uuid.UUID,
    business_timezone: str,
    scope: str = "organization",
    sku: str | None = None,
    category: str | None = None,
    lookback_days: int = 120,
    horizon_days: int = 14,
    granularity: str = "daily",
) -> dict:
    """Run model-selection forecast across organization, category, or SKU level."""
    zone = ZoneInfo(business_timezone)
    local_date_expr = cast(func.timezone(business_timezone, SalesLineItem.transaction_date), Date).label("d")
    readiness = get_predictive_readiness(
        db, business_id=business_id, business_timezone=business_timezone, lookback_days=lookback_days,
    )
    if not readiness["revenue_forecast_ready"]:
        return {"status": "insufficient_data", "scope": scope, "sku": sku,
                "forecast": [], "model_comparison": [], "limitations": readiness["blockers"]}
    cutoff, end = completed_day_window(business_timezone, lookback_days)

    filters = [
        SalesLineItem.business_id == business_id,
        SalesLineItem.transaction_date >= cutoff,
        SalesLineItem.transaction_date < end,
    ]
    metric_col = func.sum(SalesLineItem.net_amount)
    metric_label = "revenue"

    stmt = select(local_date_expr, metric_col.label("val"))
    if scope == "sku" and sku:
        stmt = stmt.select_from(SalesLineItem)
        filters.append(SalesLineItem.sku == sku)
        metric_col = func.sum(SalesLineItem.quantity)
        stmt = select(local_date_expr, metric_col.label("val"))
        metric_label = "units"
    elif scope == "category" and category:
        stmt = stmt.select_from(SalesLineItem).join(
            Product,
            (Product.business_id == SalesLineItem.business_id) & (Product.sku == SalesLineItem.sku),
        )
        filters.append(Product.category == category)

    rows = db.execute(
        stmt.where(*filters).group_by(local_date_expr).order_by(local_date_expr.asc())
    ).all()

    if not rows:
        return {
            "scope": scope,
            "sku": sku,
            "category": category,
            "data_quality": "no_data",
            "stockout_evidence": {"status": "no_data", "stockout_days_observed": 0},
            **run_model_selection_forecast([], [], horizon_days=horizon_days, granularity=granularity, metric_label=metric_label),
        }

    # Build continuous calendar series
    value_map = {r.d: float(r.val or 0) for r in rows}
    start_d = cutoff.astimezone(zone).date()
    end_d = end.astimezone(zone).date() - timedelta(days=1)
    dates: list[date] = []
    vals: list[float] = []
    cur = start_d
    while cur <= end_d:
        dates.append(cur)
        vals.append(value_map.get(cur, 0.0))
        cur += timedelta(days=1)

    # Check stockout availability evidence if SKU scoped
    stockout_days = 0
    partial_stockout_days = 0
    incomplete_days = 0
    availability_status = "not_applicable"
    if scope == "sku" and sku:
        av_rows = db.execute(
            select(ProductAvailability).where(
                ProductAvailability.business_id == business_id,
                ProductAvailability.sku == sku,
                ProductAvailability.availability_date >= start_d,
                ProductAvailability.availability_date <= end_d,
            )
        ).scalars().all()
        evidence = availability_evidence(av_rows)
        stockout_days = evidence["stockout_days_observed"]
        partial_stockout_days = evidence["partial_stockout_days"]
        incomplete_days = evidence["incomplete_observation_days"]
        availability_status = evidence["status"]

    result = run_model_selection_forecast(
        vals, dates, horizon_days=horizon_days, granularity=granularity, metric_label=metric_label
    )
    if availability_status == "observed" and stockout_days > 0:
        result["limitations"].append(
            f"{stockout_days} observed out-of-stock day(s) occurred in history; raw demand may understate true demand."
        )
    elif availability_status == "no_availability_evidence":
        result["limitations"].append(
            "No product availability evidence exists for this SKU; stockout-adjusted demand cannot be computed reliably."
        )

    return {
        "scope": scope,
        "sku": sku,
        "category": category,
        "data_quality": "ok" if result["status"] == "ok" else "insufficient_data",
        "historical_series": [
            {"date": d.isoformat(), "actual": round(v, 2)}
            for d, v in zip(dates[-60:], vals[-60:])
        ],
        "stockout_evidence": {
            "status": availability_status,
            "stockout_days_observed": stockout_days,
            "partial_stockout_days": partial_stockout_days,
            "incomplete_observation_days": incomplete_days,
        },
        **result,
    }
