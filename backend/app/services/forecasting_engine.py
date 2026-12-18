from decimal import Decimal, ROUND_HALF_UP
from typing import Literal


MINIMUM_FORECAST_HISTORY_DAYS = 28
BACKTEST_DAYS = 7

ModelName = Literal["seasonal_naive_7", "moving_average_7"]


class InsufficientForecastHistoryError(ValueError):
    pass


class InvalidForecastSeriesError(ValueError):
    pass


def _mean(values: list[Decimal], quantum: Decimal) -> Decimal:
    result = sum(values, Decimal("0")) / Decimal(len(values))
    return result.quantize(quantum, rounding=ROUND_HALF_UP)


def _mae(
    actual: list[Decimal],
    predicted: list[Decimal],
) -> Decimal:
    errors = [
        abs(observed - estimate)
        for observed, estimate in zip(actual, predicted)
    ]
    return sum(errors, Decimal("0")) / Decimal(len(errors))


def _wape_percent(
    actual: list[Decimal],
    predicted: list[Decimal],
) -> Decimal | None:
    denominator = sum(actual, Decimal("0"))

    if denominator == 0:
        return None

    numerator = sum(
        (abs(observed - estimate)
         for observed, estimate in zip(actual, predicted)),
        Decimal("0"),
    )

    return (
        numerator * Decimal("100") / denominator
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def forecast_daily_series(
    values: list[Decimal],
    *,
    horizon_days: int = 7,
    quantum: Decimal = Decimal("0.01"),
) -> dict:
    """
    Compare two transparent daily forecasting baselines.

    Backtesting uses the final seven observed days. Each prediction
    uses only observations available before that day.

    The selected model is the model with lower backtest MAE.
    Exact ties prefer seven-day seasonal naive.

    The input must represent a continuous, verified daily series.
    Missing dates must only be zero-filled after coverage is verified.
    """
    if not 1 <= horizon_days <= 28:
        raise ValueError("horizon_days must be between 1 and 28.")

    if quantum <= 0 or not quantum.is_finite():
        raise ValueError("quantum must be a positive finite Decimal.")

    normalized = []

    for value in values:
        try:
            number = Decimal(str(value))
        except Exception:
            raise InvalidForecastSeriesError(
                "Forecast observations must be valid decimal numbers."
            ) from None

        if not number.is_finite() or number < 0:
            raise InvalidForecastSeriesError(
                "Forecast observations must be finite and nonnegative."
            )

        normalized.append(number)

    if len(normalized) < MINIMUM_FORECAST_HISTORY_DAYS:
        raise InsufficientForecastHistoryError(
            f"At least {MINIMUM_FORECAST_HISTORY_DAYS} daily observations "
            "are required."
        )

    if len(normalized) > 366:
        raise InvalidForecastSeriesError(
            "The forecasting series cannot exceed 366 daily observations."
        )

    # Last-week one-step-ahead rolling-origin evaluation.
    actual = normalized[-BACKTEST_DAYS:]

    seasonal_predictions = []
    moving_average_predictions = []

    for index in range(
        len(normalized) - BACKTEST_DAYS,
        len(normalized),
    ):
        seasonal_predictions.append(normalized[index - 7])

        moving_average_predictions.append(
            _mean(
                normalized[index - 7:index],
                quantum,
            )
        )

    seasonal_mae = _mae(actual, seasonal_predictions)
    moving_mae = _mae(actual, moving_average_predictions)

    seasonal_wape = _wape_percent(
        actual,
        seasonal_predictions,
    )
    moving_wape = _wape_percent(
        actual,
        moving_average_predictions,
    )

    if seasonal_mae <= moving_mae:
        selected_model: ModelName = "seasonal_naive_7"
        selected_mae = seasonal_mae
        selected_wape = seasonal_wape
    else:
        selected_model = "moving_average_7"
        selected_mae = moving_mae
        selected_wape = moving_wape

    # Extend the observed series recursively to create future predictions.
    history = list(normalized)
    predictions = []

    for _ in range(horizon_days):
        if selected_model == "seasonal_naive_7":
            estimate = history[-7]
        else:
            estimate = _mean(history[-7:], quantum)

        estimate = max(
            estimate.quantize(quantum, rounding=ROUND_HALF_UP),
            Decimal("0"),
        )

        predictions.append(estimate)
        history.append(estimate)

    return {
        "model_name": selected_model,
        "forecast_values": predictions,
        "horizon_days": horizon_days,
        "history_days": len(normalized),
        "backtest_days": BACKTEST_DAYS,
        "backtest_mae": selected_mae,
        "backtest_wape_percent": selected_wape,
        "model_comparison": {
            "seasonal_naive_7": {
                "mae": seasonal_mae,
                "wape_percent": seasonal_wape,
            },
            "moving_average_7": {
                "mae": moving_mae,
                "wape_percent": moving_wape,
            },
        },
    }
