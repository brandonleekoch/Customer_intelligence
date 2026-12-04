"""Expanding-window forecasts, validation selection and historical error intervals."""

import numpy as np
import pandas as pd
from scipy.stats import t

from customer_intelligence.forecasting.history import TARGETS
from customer_intelligence.forecasting.models import (
    MODELS,
    ForecastUnavailable,
    forecast,
)

HORIZONS = (1, 2, 3, 4, 5, 6)
LEVELS = (80, 95)


def origin_design(months: pd.Series) -> pd.DataFrame:
    """Define expanding origins with separated validation and holdout target months."""
    n = len(months)
    min_train = 12 if n >= 18 else 3
    holdout = min(6, max(1, n // 3))
    first_holdout = n - holdout
    rows = []
    for origin in range(min_train, n):
        block = "validation" if origin < first_holdout else "holdout"
        stop = first_holdout if block == "validation" else n
        for horizon in HORIZONS:
            target = origin + horizon - 1
            if target < stop:
                rows.append(
                    (
                        block,
                        origin,
                        months.iloc[origin],
                        months.iloc[origin - 1],
                        horizon,
                        months.iloc[target],
                    )
                )
    return pd.DataFrame(
        rows,
        columns=[
            "block",
            "train_n",
            "issuance",
            "train_end",
            "horizon",
            "target_month",
        ],
    )


def interval(point: float, errors: np.ndarray, level: int) -> tuple[float, float]:
    """Approximate predictive interval from completed out-of-origin errors."""
    if point < 0 or level not in LEVELS:
        raise ValueError(
            "Prediction intervals need nonnegative forecasts and a supported level."
        )
    if not np.isfinite(point):
        return np.nan, np.nan
    errors = np.asarray(errors, dtype=float)
    errors = errors[np.isfinite(errors)]
    if len(errors) < 4:
        return np.nan, np.nan
    offset = errors.mean()
    width = (
        t.ppf((1 + level / 100) / 2, len(errors) - 1)
        * errors.std(ddof=1)
        * np.sqrt(1 + 1 / len(errors))
    )
    return float(max(0, min(point, point + offset - width))), float(
        max(point, point + offset + width)
    )


def attach_intervals(results: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
    """Use past errors only, including when earlier rows already know future actuals offline."""
    estimates = []
    successes = results.loc[results.status.eq("ok")]
    groups = {
        key: data for key, data in successes.groupby(["target", "model", "horizon"])
    }
    for row in rows.itertuples():
        comparable = groups.get((row.target, row.model, row.horizon))
        if comparable is None:
            errors = np.array([])
        else:
            known = comparable.loc[comparable.target_month.lt(row.issuance)]
            errors = (known.actual - known.prediction).to_numpy()
        calculated = [
            bound
            for level in LEVELS
            for bound in interval(row.prediction, errors, level)
        ]
        estimates.append([len(errors), *calculated])
    intervals = pd.DataFrame(
        estimates,
        index=rows.index,
        columns=[
            "interval_errors",
            "lower_80",
            "upper_80",
            "lower_95",
            "upper_95",
        ],
    )
    return rows.join(intervals)


def rolling_backtest(
    monthly: pd.DataFrame, plans: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Issue forecasts using only the history visible at each rolling origin."""
    design = origin_design(monthly.month)
    rows = []
    for n, points in design.groupby("train_n", sort=True):
        issuance = points.issuance.iloc[0]
        steps = int(points.horizon.max())
        plan_prefix = plans.loc[plans.month.lt(issuance)]
        for target in TARGETS:
            actuals = monthly[target].to_numpy(dtype=float)
            known = actuals[:n]
            scale = np.abs(np.diff(known)).mean() if n > 1 else np.nan
            for model in MODELS:
                failure = None
                try:
                    estimates = forecast(model, known, steps, target, plan_prefix)
                except ForecastUnavailable as exc:
                    failure = str(exc)
                    estimates = np.full(steps, np.nan)
                for point in points.itertuples():
                    rows.append(
                        (
                            point.block,
                            issuance,
                            point.train_end,
                            n,
                            point.target_month,
                            point.horizon,
                            target,
                            model,
                            actuals[n + point.horizon - 1],
                            estimates[point.horizon - 1],
                            scale,
                            "unavailable" if failure else "ok",
                            failure,
                        )
                    )
    raw = pd.DataFrame(
        rows,
        columns=[
            "block",
            "issuance",
            "train_end",
            "train_n",
            "target_month",
            "horizon",
            "target",
            "model",
            "actual",
            "prediction",
            "naive_scale",
            "status",
            "reason",
        ],
    )
    return attach_intervals(raw, raw), design


def forecast_metrics(rows: pd.DataFrame) -> dict:
    """Compute error, comparability and prediction interval metrics on a known sample."""
    error = rows.prediction - rows.actual
    nonzero = rows.actual.ne(0)
    scaled = rows.naive_scale.gt(0)
    denominator = rows.actual.abs().sum()
    metrics = {
        "origins": len(rows),
        "mae": float(error.abs().mean()),
        "rmse": float(np.sqrt(np.mean(error**2))),
        "mape": float(
            (error.loc[nonzero].abs() / rows.loc[nonzero, "actual"].abs()).mean()
        ),
        "mape_origins": int(nonzero.sum()),
        "wape": float(error.abs().sum() / denominator) if denominator else np.nan,
        "mase": float(
            (error.loc[scaled].abs() / rows.loc[scaled, "naive_scale"]).mean()
        ),
        "mase_origins": int(scaled.sum()),
        "bias": float(error.mean()),
    }
    for level in LEVELS:
        lower, upper = rows[f"lower_{level}"], rows[f"upper_{level}"]
        available = lower.notna() & upper.notna()
        metrics[f"coverage_{level}"] = float(
            rows.actual.loc[available]
            .between(lower[available], upper[available])
            .mean()
        )
        metrics[f"width_{level}"] = float((upper - lower).mean())
        metrics[f"interval_origins_{level}"] = int(available.sum())
    return metrics


def choose_models(
    results: pd.DataFrame, design: pd.DataFrame
) -> tuple[dict[str, str], pd.DataFrame, pd.DataFrame]:
    """Select on complete one-step validation and compare on common origins."""
    expected = design.loc[
        design.block.eq("validation") & design.horizon.eq(1), "issuance"
    ].nunique()
    selected, evaluations, selection = {}, [], []
    for target in TARGETS:
        target_data = results.loc[results.target.eq(target) & results.status.eq("ok")]
        valid = target_data.loc[
            target_data.block.eq("validation") & target_data.horizon.eq(1)
        ]
        candidates = []
        for model in MODELS:
            outcomes = valid.loc[valid.model.eq(model)]
            qualified = expected > 0 and len(outcomes) == expected
            mae = float((outcomes.prediction - outcomes.actual).abs().mean())
            if qualified:
                candidates.append((mae, MODELS.index(model), model))
            selection.append(
                {
                    "target": target,
                    "model": model,
                    "validation_origins": len(outcomes),
                    "expected_origins": expected,
                    "qualified": qualified,
                    "validation_mae": mae,
                }
            )
        chosen = min(candidates)[2] if candidates else "Last observed"
        selected[target] = chosen
        eligible = [item[2] for item in candidates] or [chosen]
        comparable = target_data.loc[target_data.model.isin(eligible)]
        for (block, horizon), group in comparable.groupby(["block", "horizon"]):
            common = group.groupby("issuance").model.nunique()
            group = group.loc[
                group.issuance.isin(common.index[common.eq(len(eligible))])
            ]
            for model, subset in group.groupby("model"):
                evaluations.append(
                    {
                        "target": target,
                        "block": block,
                        "horizon": horizon,
                        "model": model,
                        "selected": model == chosen,
                        **forecast_metrics(subset),
                    }
                )
    return selected, pd.DataFrame(evaluations), pd.DataFrame(selection)


def forward(
    monthly: pd.DataFrame,
    plans: pd.DataFrame,
    selected: dict[str, str],
    results: pd.DataFrame,
) -> pd.DataFrame:
    """Forecast six steps with fixed specifications, recording a failed forward refit."""
    issuance = monthly.month.iloc[-1] + pd.offsets.MonthBegin()
    rows = []
    for target, model in selected.items():
        try:
            predictions = forecast(model, monthly[target].to_numpy(), 6, target, plans)
            status, reason = "ok", None
        except ForecastUnavailable as exc:
            predictions = np.full(6, np.nan)
            status, reason = "unavailable", str(exc)
        for horizon, prediction in enumerate(predictions, 1):
            rows.append(
                (
                    target,
                    model,
                    issuance,
                    issuance + pd.offsets.MonthBegin(horizon - 1),
                    horizon,
                    prediction,
                    status,
                    reason,
                )
            )
    draft = pd.DataFrame(
        rows,
        columns=[
            "target",
            "model",
            "issuance",
            "target_month",
            "horizon",
            "prediction",
            "status",
            "reason",
        ],
    )
    return attach_intervals(results, draft)
