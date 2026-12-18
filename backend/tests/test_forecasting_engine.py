from decimal import Decimal

import pytest

from app.services.forecasting_engine import (
    InsufficientForecastHistoryError,
    InvalidForecastSeriesError,
    forecast_daily_series,
)


def test_forecast_requires_at_least_28_daily_observations():
    with pytest.raises(InsufficientForecastHistoryError):
        forecast_daily_series(
            [Decimal("10.00")] * 27
        )


def test_seasonal_naive_wins_for_repeating_weekly_pattern():
    weekly_pattern = [
        Decimal("0"),
        Decimal("10"),
        Decimal("20"),
        Decimal("30"),
        Decimal("40"),
        Decimal("50"),
        Decimal("60"),
    ]
    values = weekly_pattern * 4

    result = forecast_daily_series(values, horizon_days=7)

    assert result["model_name"] == "seasonal_naive_7"
    assert result["backtest_mae"] == Decimal("0")
    assert result["forecast_values"] == weekly_pattern


def test_moving_average_wins_for_linear_upward_trend():
    values = [Decimal(str(value)) for value in range(1, 29)]

    result = forecast_daily_series(values, horizon_days=7)

    assert result["model_name"] == "moving_average_7"
    assert (
        result["model_comparison"]["moving_average_7"]["mae"]
        < result["model_comparison"]["seasonal_naive_7"]["mae"]
    )
    assert len(result["forecast_values"]) == 7


def test_constant_series_produces_constant_forecast():
    result = forecast_daily_series(
        [Decimal("100.00")] * 28,
        horizon_days=14,
    )

    assert result["model_name"] == "seasonal_naive_7"
    assert result["forecast_values"] == [
        Decimal("100.00")
    ] * 14


def test_zero_sales_series_has_undefined_wape():
    result = forecast_daily_series(
        [Decimal("0")] * 28,
        horizon_days=7,
    )

    assert result["backtest_mae"] == Decimal("0")
    assert result["backtest_wape_percent"] is None


@pytest.mark.parametrize(
    "values",
    [
        [Decimal("-1")] * 28,
        [Decimal("NaN")] * 28,
        [Decimal("Infinity")] * 28,
        ["not-a-number"] * 28,
    ],
)
def test_invalid_observations_are_rejected(values):
    with pytest.raises(InvalidForecastSeriesError):
        forecast_daily_series(values)


def test_forecast_rejects_invalid_horizon():
    with pytest.raises(ValueError):
        forecast_daily_series(
            [Decimal("10")] * 28,
            horizon_days=0,
        )

    with pytest.raises(ValueError):
        forecast_daily_series(
            [Decimal("10")] * 28,
            horizon_days=29,
        )


def test_backtest_uses_exactly_last_seven_observations():
    values = [Decimal("5")] * 28

    result = forecast_daily_series(values)

    assert result["backtest_days"] == 7
    assert result["history_days"] == 28
    assert len(result["forecast_values"]) == 7
    assert set(result["model_comparison"]) == {
        "seasonal_naive_7",
        "moving_average_7",
    }
