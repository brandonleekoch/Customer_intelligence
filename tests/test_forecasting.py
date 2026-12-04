"""Calendar, temporal leakage, financial identity and Monte Carlo checks."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from customer_intelligence.data.pipeline import build, generate
from customer_intelligence.forecasting.backtest import (
    attach_intervals,
    choose_models,
    forecast_metrics,
    forward,
    interval,
    origin_design,
    rolling_backtest,
)
from customer_intelligence.forecasting.drivers import (
    Assumptions,
    apportion,
    conditional_simulation,
    historical_assumptions,
    ledger,
    project,
    read_scenarios,
    sensitivity,
)
from customer_intelligence.forecasting.history import (
    TARGETS,
    load_history,
    validate_history,
)
from customer_intelligence.forecasting.models import ForecastUnavailable, forecast


@pytest.fixture(scope="module")
def snapshot(
    tmp_path_factory: pytest.TempPathFactory,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    directory = tmp_path_factory.mktemp("forecast-snapshot")
    config = Path(__file__).resolve().parents[1] / "config" / "small.toml"
    generate(directory / "raw", config.read_bytes())
    build(directory / "raw", directory / "processed")
    return load_history(directory / "processed" / "customer_intelligence.duckdb")


def test_canonical_calendar_and_monthly_reconciliation(snapshot) -> None:
    monthly, plan = snapshot
    assert monthly.month.tolist() == list(
        pd.date_range("2024-01-01", periods=6, freq="MS")
    )
    assert monthly.acquisitions.sum() == 160
    assert monthly.closing_subscribers.iloc[-1] == 125
    assert monthly.cash_collections.sum() == 20_203
    assert len(plan) == 18
    with pytest.raises(ValueError, match="calendar"):
        validate_history(monthly.iloc[[0, 1, 1, 3, 4, 5]], plan)
    broken = monthly.assign(ending_mrr=monthly.ending_mrr + 1)
    with pytest.raises(ValueError, match="movement"):
        validate_history(broken, plan)
    with pytest.raises(ValueError, match="Plan-level"):
        validate_history(
            monthly, plan.assign(cash_collections=plan.cash_collections + 1)
        )


def test_default_temporal_alignment() -> None:
    months = pd.Series(pd.date_range("2024-01-01", periods=24, freq="MS"))
    design = origin_design(months)
    assert design.train_end.lt(design.issuance).all()
    assert design.loc[
        design.block.eq("validation"), "target_month"
    ].max() == pd.Timestamp("2025-06-01")
    assert design.loc[design.block.eq("holdout"), "issuance"].min() == pd.Timestamp(
        "2025-07-01"
    )
    for block in ("validation", "holdout"):
        subset = design.loc[design.block.eq(block)]
        assert subset.groupby("horizon").size().to_dict() == {
            1: 6,
            2: 5,
            3: 4,
            4: 3,
            5: 2,
            6: 1,
        }
        for row in subset.itertuples():
            assert row.target_month == row.issuance + pd.offsets.MonthBegin(
                row.horizon - 1
            )


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Last observed", [9, 9, 9]),
        ("Historical mean", [5, 5, 5]),
        ("Drift", [13, 17, 21]),
    ],
)
def test_naive_benchmarks(name: str, expected: list[int]) -> None:
    np.testing.assert_allclose(
        forecast(name, np.array([1, 5, 9]), 3, "ending_mrr"), expected
    )


def test_seasonal_alignment_and_insufficient_history() -> None:
    values = np.arange(1, 16)
    result = forecast("Seasonal naive", values, 14, "ending_mrr")
    np.testing.assert_array_equal(result, [*range(4, 16), 4, 5])
    with pytest.raises(ForecastUnavailable, match="12 months"):
        forecast("Seasonal naive", values[:6], 1, "ending_mrr")
    with pytest.raises(ForecastUnavailable, match="Constant"):
        forecast("Holt trend", np.ones(12), 1, "ending_mrr")
    np.testing.assert_allclose(
        forecast("Drift", np.array([9, 3]), 2, "ending_mrr"), [0, 0]
    )


def test_holdout_values_do_not_change_selection_or_earlier_forecasts(snapshot) -> None:
    monthly, plans = snapshot
    before, design = rolling_backtest(monthly, plans)
    modified = monthly.copy()
    modified.loc[modified.month.ge("2024-05-01"), list(TARGETS)] *= 10
    after, _ = rolling_backtest(modified, plans)
    assert choose_models(before, design)[0] == choose_models(after, design)[0]
    for frame in (before, after):
        assert (
            frame.loc[frame.model.eq("Seasonal naive"), "status"]
            .eq("unavailable")
            .all()
        )
    mask = before.issuance.le("2024-05-01")
    np.testing.assert_allclose(
        before.loc[mask, "prediction"], after.loc[mask, "prediction"], equal_nan=True
    )


def test_error_metrics_and_zero_denominators() -> None:
    rows = pd.DataFrame(
        {
            "actual": [0, 10],
            "prediction": [5, 8],
            "naive_scale": [0, 4],
            "lower_80": [np.nan, 4],
            "upper_80": [np.nan, 9],
            "lower_95": [np.nan, 1],
            "upper_95": [np.nan, 12],
        }
    )
    results = forecast_metrics(rows)
    assert results["mae"] == 3.5 and results["rmse"] == pytest.approx(np.sqrt(14.5))
    assert results["bias"] == 1.5 and results["mape"] == pytest.approx(0.2)
    assert results["wape"] == 0.7 and results["mase"] == 0.5
    assert results["mape_origins"] == results["mase_origins"] == 1
    assert results["coverage_80"] == 0 and results["coverage_95"] == 1
    zeros = forecast_metrics(rows.assign(actual=0, naive_scale=0))
    assert (
        np.isnan(zeros["wape"]) and np.isnan(zeros["mase"]) and np.isnan(zeros["mape"])
    )


def test_interval_order_and_observability() -> None:
    error = np.array([-12, -7, 2, 6])
    assert np.isnan(interval(10, error[:3], 95)).all()
    low, high = interval(10, error, 80)
    low95, high95 = interval(10, error, 95)
    assert 0 <= low95 <= low <= 10 <= high <= high95
    past = pd.DataFrame(
        {
            "target": "ending_mrr",
            "model": "Last observed",
            "horizon": 1,
            "status": "ok",
            "target_month": pd.date_range("2025-01-01", periods=5, freq="MS"),
            "actual": [7, 9, 14, 17, 1000],
            "prediction": 10,
        }
    )
    issuance = past.iloc[[-1]].assign(issuance=pd.Timestamp("2025-05-01"))
    result = attach_intervals(past, issuance).iloc[0]
    assert result.interval_errors == 4
    assert result.upper_95 < 40


def test_deterministic_financial_drivers(snapshot) -> None:
    _, plan = snapshot
    cases = read_scenarios()
    actual, detail = project(plan, cases["base"], 12)
    assert actual.opening_subscribers.iloc[0] == 125
    assert (actual.acquisitions == 250).all()
    assert actual.closing_subscribers.eq(
        actual.opening_subscribers + actual.acquisitions - actual.cancellations
    ).all()
    assert actual.ending_mrr.eq(
        actual.opening_mrr + actual.new_mrr - actual.churned_mrr
    ).all()
    assert np.allclose(
        actual.cash_collections + actual.failed_amount,
        actual.opening_mrr + actual.new_mrr,
    )
    assert len(detail) == 36 and np.isclose(sum(historical_assumptions(plan).mix), 1)
    assert apportion(7, (0.6, 0.3, 0.1)).tolist() == [4, 2, 1]
    with pytest.raises(ValueError, match="cancellations"):
        ledger(
            np.array([1]), np.array([0]), np.array([2]), np.array([0]), np.array([19])
        )
    with pytest.raises(ValueError, match="sum to one"):
        Assumptions(1, (0.1,) * 3, (0.1,) * 3, (0.1,) * 3)


def test_monte_carlo_ledger_and_reproducibility(snapshot) -> None:
    _, plan = snapshot
    assumptions = read_scenarios()["base"]
    summary, trials = conditional_simulation(plan, assumptions, 60, 2026)
    repeated, _ = conditional_simulation(plan, assumptions, 60, 2026)
    pd.testing.assert_frame_equal(summary, repeated)
    assert trials.cancellations.le(trials.opening_subscribers).all()
    assert trials.closing_subscribers.eq(
        trials.opening_subscribers + trials.acquisitions - trials.cancellations
    ).all()
    assert trials.ending_mrr.eq(
        trials.opening_mrr + trials.new_mrr - trials.churned_mrr
    ).all()
    assert trials.failed_payments.le(trials.payment_attempts).all()
    assert (
        trials.cash_collections.add(trials.failed_amount)
        .eq(trials.opening_mrr + trials.new_mrr)
        .all()
    )
    assert (
        summary.p025.le(summary["median"]).all()
        and summary["median"].le(summary.p975).all()
    )
    assert summary.probability_below_target.dropna().between(0, 1).all()


def test_sensitivity_and_small_forward(snapshot) -> None:
    monthly, plan = snapshot
    cases = read_scenarios()
    values, breakeven = sensitivity(plan, cases["base"])
    payment = values.loc[
        values.factor.eq("Payment failure") & values.requested_change.gt(0)
    ].iloc[0]
    assert payment.ending_mrr_change == 0 and payment.cumulative_cash_change < 0
    assert breakeven is not None and breakeven > 0
    results, design = rolling_backtest(monthly, plan)
    selected, metrics, _ = choose_models(results, design)
    assert set(selected) == set(TARGETS)
    assert set(metrics.horizon) == {1, 2}
    forecast_rows = forward(monthly, plan, selected, results)
    assert set(forecast_rows.horizon) == set(range(1, 7))
    assert forecast_rows.prediction.ge(0).all()
