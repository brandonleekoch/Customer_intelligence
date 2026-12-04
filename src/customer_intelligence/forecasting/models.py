"""Compact, fixed forecast specifications for short monthly histories."""

import warnings

import numpy as np
import pandas as pd
from statsmodels.tools.sm_exceptions import ConvergenceWarning
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from customer_intelligence.forecasting.drivers import historical_assumptions, project

MODELS = (
    "Last observed",
    "Historical mean",
    "Drift",
    "Seasonal naive",
    "Simple exponential smoothing",
    "Holt trend",
    "Damped Holt",
    "ARIMA(0,1,1)",
    "ARIMA(1,1,0)",
    "Historical drivers",
)
MIN_HISTORY = {
    "Last observed": 1,
    "Historical mean": 1,
    "Drift": 2,
    "Seasonal naive": 12,
    "Simple exponential smoothing": 4,
    "Holt trend": 8,
    "Damped Holt": 8,
    "ARIMA(0,1,1)": 8,
    "ARIMA(1,1,0)": 8,
    "Historical drivers": 3,
}


class ForecastUnavailable(ValueError):
    """A candidate lacks history or produced an unusable fit."""


def forecast(
    model: str,
    values: np.ndarray,
    steps: int,
    target: str,
    plans: pd.DataFrame | None = None,
) -> np.ndarray:
    """Issue nonnegative point forecasts from a single known history prefix."""
    n = len(values)
    if model not in MIN_HISTORY or steps < 1:
        raise ValueError("Expected a recognized model and positive horizon.")
    if n < MIN_HISTORY[model]:
        raise ForecastUnavailable(
            f"Requires {MIN_HISTORY[model]} months, received {n}."
        )
    values = np.asarray(values, dtype=float)
    if not np.isfinite(values).all():
        raise ForecastUnavailable("History contains an undefined observation.")
    if model == "Last observed":
        result = np.repeat(values[-1], steps)
    elif model == "Historical mean":
        result = np.repeat(values.mean(), steps)
    elif model == "Drift":
        result = values[-1] + np.arange(1, steps + 1) * (values[-1] - values[0]) / (
            n - 1
        )
    elif model == "Seasonal naive":
        result = np.resize(values[-12:], steps)
    elif model == "Historical drivers":
        if plans is None:
            raise ForecastUnavailable("Plan-level history is required.")
        path, _ = project(plans, historical_assumptions(plans), steps)
        result = path[target].to_numpy()
    else:
        result = fitted_forecast(model, values, steps)
    result = np.asarray(result, dtype=float)
    if result.shape != (steps,) or not np.isfinite(result).all():
        raise ForecastUnavailable("Nonfinite or incomplete point forecast.")
    return np.maximum(0, result)


def fitted_forecast(model: str, values: np.ndarray, steps: int) -> np.ndarray:
    """Fit explicit low-order specifications, checking optimizer convergence."""
    # Scaling makes optimization more stable on USD series without changing units.
    scale = max(1, float(np.abs(values).max()))
    observed = values / scale
    if np.ptp(observed) == 0:
        raise ForecastUnavailable(
            "Constant history has no estimable component dynamics."
        )
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("error", category=ConvergenceWarning)
            if model.startswith("ARIMA"):
                order = (0, 1, 1) if model == "ARIMA(0,1,1)" else (1, 1, 0)
                fitted = ARIMA(observed, order=order, trend="n").fit(
                    method_kwargs={"maxiter": 100}
                )
                if not fitted.mle_retvals.get("converged", False):
                    raise ForecastUnavailable("ARIMA optimization failed to converge.")
            else:
                trend = None if model == "Simple exponential smoothing" else "add"
                fitted = ExponentialSmoothing(
                    observed,
                    trend=trend,
                    damped_trend=model == "Damped Holt",
                    initialization_method="estimated",
                ).fit()
                if not fitted.mle_retvals.success:
                    raise ForecastUnavailable(
                        "Exponential smoothing optimization failed to converge."
                    )
            return np.asarray(fitted.forecast(steps)) * scale
    except (
        ConvergenceWarning,
        ValueError,
        np.linalg.LinAlgError,
        FloatingPointError,
    ) as exc:
        raise ForecastUnavailable(str(exc)) from exc
