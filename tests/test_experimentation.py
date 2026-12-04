"""Regression and hand-calculated checks for randomized experiment analysis."""

from collections.abc import Iterator
from datetime import date
from importlib.resources import files

import duckdb
import numpy as np
import pandas as pd
import pytest

from customer_intelligence.experimentation.adjustment import analysis_frame
from customer_intelligence.experimentation.dataset import outcomes
from customer_intelligence.experimentation.inference import (
    allocation,
    binary,
    bootstrap_mean,
    continuous,
    holm,
)
from customer_intelligence.experimentation.planning import (
    decision,
    impact,
    mde,
    power,
    required_sample,
)
from customer_intelligence.experimentation.survival import (
    kaplan_meier,
    logrank,
    survival_tables,
)


@pytest.fixture
def snapshot() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as con:
        con.execute(
            files("customer_intelligence.data").joinpath("schema.sql").read_text()
        )
        con.execute("""
            INSERT INTO customers VALUES
                (1,'2024-01-01','NA'), (2,'2024-02-02','NA'),
                (3,'2024-03-02','EMEA'), (4,'2024-03-03','APAC'), (5,'2024-01-02','NA');
            INSERT INTO subscriptions VALUES
                (1,1,'2024-01-01','2024-03-01','basic',19),
                (2,2,'2024-02-02',NULL,'pro',49), (3,3,'2024-03-02',NULL,'team',99),
                (4,4,'2024-03-03',NULL,'basic',19), (5,5,'2024-01-02','2024-04-01','basic',19);
            INSERT INTO experiment_assignments
                SELECT customer_id,'onboarding_v1',acquired_on,
                       IF(customer_id % 2 = 0, 'control', 'treatment') FROM customers;
            INSERT INTO product_events VALUES
                (1,1,'2024-01-01','session',NULL),(2,1,'2024-01-02','session',NULL),
                (3,1,'2024-01-03','session',NULL),(4,1,'2024-01-04','session',NULL),
                (5,1,'2024-01-05','session',NULL),(6,1,'2024-01-31','session',NULL),
                (7,1,'2024-01-30 23:59:59','search',NULL);
            INSERT INTO support_tickets VALUES
                (1,1,'2024-01-03','billing'),(2,1,'2024-01-31','technical');
            INSERT INTO transactions VALUES
                (1,1,'2024-01-01',19,'failed'),(2,1,'2024-01-31',19,'paid');
        """)
        yield con


def test_exposure_window_itt_and_administrative_censoring(
    snapshot: duckdb.DuckDBPyConnection,
) -> None:
    data = outcomes(snapshot, date(2024, 1, 1), date(2024, 4, 1)).set_index(
        "customer_id"
    )
    assert data.index.tolist() == [1, 2, 3, 4, 5]
    first = data.loc[1]
    assert first.activated and first.events_30 == 6 and first.sessions_30 == 5
    assert first.tickets_30 == first.charges_30 == first.failures_30 == 1
    assert first.cash_30 == 0 and first.canceled
    assert not first.retained_60 and first.survival_days == 60
    assert data.loc[3, "eligible_30"] and data.loc[3, "events_30"] == 0
    assert not data.loc[3, "activated"]
    assert not data.loc[4, "eligible_30"] and pd.isna(data.loc[4, "activated"])
    assert not data.loc[2, "eligible_60"] and pd.isna(data.loc[2, "retained_60"])
    assert data.loc[5, "eligible_90"] and not data.loc[5, "retained_90"]
    assert data.loc[5, "canceled"] and data.loc[5, "survival_days"] == 90


@pytest.mark.parametrize(
    "change",
    [
        "DELETE FROM experiment_assignments WHERE customer_id = 1",
        "UPDATE experiment_assignments SET assigned_at = '2024-01-02' WHERE customer_id = 1",
        """
    CREATE OR REPLACE TABLE experiment_assignments AS SELECT * FROM experiment_assignments
    UNION ALL SELECT * FROM experiment_assignments WHERE customer_id = 1
    """,
    ],
)
def test_invalid_assignment_population(
    snapshot: duckdb.DuckDBPyConnection, change: str
) -> None:
    snapshot.execute(change)
    with pytest.raises(ValueError, match="Invalid onboarding assignment"):
        outcomes(snapshot, date(2024, 1, 1), date(2024, 4, 1))


def test_binary_absolute_relative_and_interval() -> None:
    result = binary(np.r_[np.ones(50), np.zeros(50)], np.r_[np.ones(65), np.zeros(35)])
    assert (result.n_control, result.n_treatment) == (100, 100)
    assert (result.successes_control, result.successes_treatment) == (50, 65)
    assert result.effect == pytest.approx(0.15)
    assert result.relative == pytest.approx(0.30)
    assert result.lower == pytest.approx(0.013, abs=0.003)
    assert result.upper == pytest.approx(0.280, abs=0.004)
    assert result.test == "Two-proportion z"
    assert result.p_value == pytest.approx(0.032, abs=0.002)


def test_sparse_binary_and_zero_denominators() -> None:
    result = binary(np.zeros(3), np.ones(3))
    assert result.effect == 1 and result.relative is None
    assert result.test == "Fisher exact" and result.p_value == pytest.approx(0.1)
    assert result.lower < 1 and result.upper == pytest.approx(1)
    same = binary(np.ones(3), np.ones(3))
    assert same.effect == 0 and same.p_value == 1
    empty = binary(np.array([]), np.zeros(3))
    assert empty.control is None and empty.p_value is None


def test_continuous_bootstrap_and_constant_samples() -> None:
    control, treatment = np.array([0, 1, 2, 3]), np.array([1, 3, 4, 6])
    first = bootstrap_mean(control, treatment, 150)
    assert np.array_equal(first, bootstrap_mean(control, treatment, 150))
    assert not np.array_equal(first, bootstrap_mean(control, treatment, 150, 12))
    effect = continuous(control, treatment, first)
    assert effect.effect == 2 and effect.lower < 2 < effect.upper
    assert effect.p_value == pytest.approx(0.17, abs=0.02)
    assert continuous(np.ones(2), np.ones(2), np.zeros(10)).p_value == 1
    assert continuous(np.ones(1), np.ones(1), np.zeros(10)).lower is None


def test_srm_holm_and_planning() -> None:
    assert not allocation(pd.DataFrame({"variant": ["control", "treatment"] * 20}))[
        "flag"
    ]
    assert allocation(pd.DataFrame({"variant": ["control"] * 30}))["flag"]
    assert holm(pd.Series([0.01, 0.04, 0.02])).tolist() == pytest.approx(
        [0.03, 0.04, 0.04]
    )
    assert holm(pd.Series([0.01, np.nan, 0.02])).iloc[0] == pytest.approx(0.03)
    n = required_sample(0.50, 0.02)
    assert 9700 < n < 9900
    assert power(0.5, 0.02, n) >= 0.8 > power(0.5, 0.02, n - 1)
    assert mde(0.5, n) == pytest.approx(0.02, abs=1e-5)
    assert required_sample(0.5, 0.02, 0.9) > n


def test_survival_ties_and_edge_cases() -> None:
    days = np.array([4, 2, 1, 2])
    event = np.array([False, False, True, True])
    curve = kaplan_meier(days, event)
    assert curve.at_risk.tolist() == [4, 3, 1]
    assert curve.censored.tolist() == [0, 1, 1]
    assert curve.survival.tolist() == pytest.approx([0.75, 0.50, 0.50])
    assert (curve.lower <= curve.survival).all() and (
        curve.upper >= curve.survival
    ).all()
    assert (
        logrank(days, np.zeros(4, dtype=bool), np.array([True, False, True, False]))
        is None
    )
    _, selected, summary = survival_tables(
        pd.DataFrame(
            {
                "variant": ["control", "treatment"],
                "survival_days": [35, 35],
                "canceled": [False, False],
            }
        )
    )
    assert summary["arms"]["control"]["median_days"] is None
    assert selected.loc[selected.days.eq(60), "survival"].isna().all()


def test_baseline_allowlist_and_business_policy(
    snapshot: duckdb.DuckDBPyConnection,
) -> None:
    frame = outcomes(snapshot, date(2024, 1, 1), date(2024, 4, 1))
    model = analysis_frame(frame, "activated")
    assert set(model) == {"activated", "treated", "plan", "region", "cohort"}
    with pytest.raises(ValueError, match="Unsupported"):
        analysis_frame(frame, "canceled")
    n = 20_000
    control = np.r_[np.ones(10_000), np.zeros(10_000)]
    treatment = np.r_[np.ones(10_200), np.zeros(9_800)]
    activation = binary(control, np.r_[np.ones(11_000), np.zeros(9_000)])
    retention = binary(control, treatment)
    money = impact(activation, retention).set_index("metric")
    assert len(treatment) == n
    assert money.loc["Incremental retained at day 90", "estimate"] == pytest.approx(100)
    assert money.loc[
        "Break-even cost per assigned customer (USD)", "estimate"
    ] == pytest.approx(0.28)
    assert money.loc[
        "Net contribution at $0.20 per customer (USD)", "estimate"
    ] == pytest.approx(800)
    guard = binary(control, control, alpha=0.1)
    guards = dict(any_ticket=guard, any_failure=guard, retained_90=guard)
    assert decision(activation, guards, False) == "Recommend rollout"
    assert decision(activation, guards, True) == "Recommend continued experimentation"
    assert (
        decision(binary(control, control), guards, False) == "Recommend against rollout"
    )
