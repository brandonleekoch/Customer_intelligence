"""Descriptive time-series diagnostics for the observed calendar."""

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import acf, adfuller, pacf

from customer_intelligence.forecasting.history import TARGETS


def describe(monthly: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Report trends, descriptive lag correlations and cautious stationarity checks."""
    lag_rows, stationarity, summary = [], [], []
    for target in TARGETS:
        base = monthly[target].to_numpy(dtype=float)
        changes = np.diff(base)
        peak = int(np.argmax(base))
        summary.append(
            (
                target,
                len(base),
                float(base[0]),
                float(base[-1]),
                float(base[peak]),
                monthly.month.iloc[peak],
                float(changes.mean()) if len(changes) else np.nan,
                float(changes.std(ddof=1)) if len(changes) > 1 else np.nan,
            )
        )
        for form, values in (("level", base), ("first difference", changes)):
            if len(values) >= 6 and np.ptp(values) > 0:
                lags = min(8, len(values) // 2 - 1)
                corr = acf(values, nlags=lags, fft=False)
                partial = pacf(values, nlags=lags, method="ywm")
                lag_rows.extend(
                    (target, form, lag, a, b, len(values))
                    for lag, (a, b) in enumerate(zip(corr, partial, strict=True))
                )
            if len(values) >= 12 and np.ptp(values) > 0:
                statistic, p_value, used, nobs, _ = adfuller(
                    values, maxlag=1, autolag=None, regression="c"
                )
                stationarity.append((target, form, statistic, p_value, used, nobs))
    money = ["ending_mrr", "cash_collections"]
    drivers = [
        "acquisitions",
        "cancellations",
        "new_mrr",
        "churned_mrr",
        "failed_amount",
    ]
    return {
        "trend_summary": pd.DataFrame(
            summary,
            columns=[
                "target",
                "months",
                "first",
                "last",
                "peak",
                "peak_month",
                "mean_change",
                "change_sd",
            ],
        ),
        "autocorrelation": pd.DataFrame(
            lag_rows, columns=["target", "form", "lag", "acf", "pacf", "n"]
        ),
        "stationarity": pd.DataFrame(
            stationarity, columns=["target", "form", "adf", "p_value", "lags", "n"]
        ),
        "driver_correlations": monthly[money + drivers]
        .diff()
        .corr()
        .rename_axis("series")
        .reset_index(),
    }
