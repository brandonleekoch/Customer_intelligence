"""Boundary, leakage, model and policy checks with small reproducible fixtures."""

from collections.abc import Iterator
from datetime import date
from importlib.resources import files

import duckdb
import numpy as np
import pandas as pd
import pytest

from customer_intelligence.analytics.queries import prepare
from customer_intelligence.features.dataset import (
    CATEGORICAL,
    FEATURES,
    NUMERIC,
    materialize,
)
from customer_intelligence.models.evaluation import (
    metrics,
    prioritized,
    score_population,
    threshold_search,
)
from customer_intelligence.models.segmentation import segment
from customer_intelligence.models.temporal import split_temporal
from customer_intelligence.models.training import (
    ChurnModel,
    calibrate,
    fit_candidates,
    predictors,
    preprocess,
)


@pytest.fixture
def canonical() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as con:
        con.execute(
            files("customer_intelligence.data").joinpath("schema.sql").read_text()
        )
        con.execute("""
            INSERT INTO customers VALUES (1,'2024-01-16','NA'),(2,'2024-01-01','EMEA'),(3,'2024-02-01','APAC');
            INSERT INTO subscriptions VALUES (1,1,'2024-01-16','2024-03-01','basic',19),
                     (2,2,'2024-01-01',NULL,'pro',49),(3,3,'2024-02-01',NULL,'team',99);
            INSERT INTO churn_events VALUES (1,'2024-03-01');
            INSERT INTO experiment_assignments VALUES
                (1,'onboarding_v1','2024-01-16','treatment'), (3,'onboarding_v1','2024-02-01','control');
            INSERT INTO product_events VALUES
                (1,1,'2024-01-17','session',NULL),(2,1,'2024-01-19','search',NULL),
                (3,1,'2024-01-31 23:59:59','export',NULL),(4,1,'2024-01-31','session',NULL),
                (5,1,'2024-02-01','session',NULL),(6,2,'2024-03-01','search',NULL);
            INSERT INTO transactions VALUES (1,1,'2024-01-16',19,'failed'),
                     (2,1,'2024-02-01',19,'failed'), (3,2,'2024-01-01',49,'paid');
            INSERT INTO support_tickets VALUES (1,1,'2024-01-30','billing'),(2,1,'2024-02-01','technical');
            CREATE SCHEMA raw;
            CREATE TABLE raw.product_events AS SELECT * FROM main.product_events;
        """)
        prepare(con, date(2024, 1, 1), date(2024, 4, 1))
        materialize(con)
        yield con


def test_feature_availability_target_and_history(
    canonical: duckdb.DuckDBPyConnection,
) -> None:
    data = canonical.sql("SELECT * FROM churn_features").df()
    assert not data.duplicated(["customer_id", "cutoff"]).any()
    assert set(FEATURES).issubset(data)
    first = data[(data.customer_id == 1) & data.cutoff.eq("2024-02-01")].iloc[0]
    assert first.churn == 1  # cancellation exactly at the outcome horizon
    assert first.events_1m == 4 and first.sessions_1m == 2
    assert (
        first.searches_1m
        == first.exports_1m
        == first.failures_1m
        == first.tickets_1m
        == 1
    )
    assert first.billing_tickets == 1 and first.technical_tickets == 0
    assert first.exposure_days == 16 and first.event_rate == 7.5
    assert first.active_days == 3
    assert first.partial_month and first.no_previous_month
    assert pd.isna(first.event_rate_change)
    assert first.days_since_event == 1 and first.days_since_failure == 16
    assert not data.loc[data.cutoff.eq("2024-03-01"), "customer_id"].eq(1).any()
    assert not data.loc[data.cutoff.eq("2024-02-01"), "customer_id"].eq(3).any()
    current = data.loc[data.cutoff.eq("2024-04-01")]
    assert current.churn.isna().all() and set(current.customer_id) == {2, 3}
    zero = current.loc[current.customer_id.eq(3)].iloc[0]
    assert zero.zero_activity and zero.events_1m == 0 and pd.isna(zero.days_since_event)
    assert zero.months_3m == 2 and pd.isna(zero.failure_rate_history)


def test_temporal_splits_and_horizon_purge() -> None:
    dates = pd.date_range("2024-02-01", periods=4, freq="MS")
    frame = pd.DataFrame(
        {"cutoff": dates.repeat(2), "customer_id": [1, 2] * 4, "churn": [0, 1] * 4}
    )
    frame["horizon_end"] = frame.cutoff + pd.offsets.MonthBegin()
    parts = split_temporal(frame)
    assert list(parts) == ["train", "calibration", "validation", "test"]
    assert all(len(part) == 2 for part in parts.values())
    frame.loc[0, "horizon_end"] += pd.Timedelta(days=1)
    with pytest.raises(ValueError, match="unavailable labels"):
        split_temporal(frame)


@pytest.fixture
def sample() -> pd.DataFrame:
    rng = np.random.default_rng(9)
    data = pd.DataFrame({name: rng.uniform(0, 10, 100) for name in NUMERIC})
    for name in CATEGORICAL:
        data[name] = np.where(data.event_rate.gt(5), "first", "second")
    return data.assign(
        customer_id=np.arange(100),
        cutoff=pd.Timestamp("2024-03-01"),
        churn=data.event_rate.gt(7).astype(int),
        horizon_end=pd.Timestamp("2024-04-01"),
    )


def test_allowlist_preprocessing_isolation_and_unknown_categories(
    sample: pd.DataFrame,
) -> None:
    train = predictors(sample.iloc[:60].assign(leaked_end="future"))
    fit = preprocess(True).fit(train)
    median = fit.named_transformers_["num"].named_steps["impute"].statistics_[0]
    assert median == pytest.approx(train.monthly_price.median())
    unseen = predictors(sample.iloc[60:].assign(plan="unseen", monthly_price=99_000))
    transformed = fit.transform(unseen)
    assert np.isfinite(transformed).all()
    assert fit.named_transformers_["num"].named_steps["impute"].statistics_[0] == median
    assert set(train.columns) == set(FEATURES)
    for missing in ("plan", "events_1m"):
        with pytest.raises(ValueError, match="Missing scoring"):
            predictors(sample.drop(columns=missing))


def test_models_calibration_and_probability_bounds(sample: pd.DataFrame) -> None:
    train, calibration, validation = (
        sample.iloc[:60],
        sample.iloc[60:80],
        sample.iloc[80:],
    )
    models = fit_candidates(predictors(train), train.churn, quick=True)
    assert len(models) == 5
    for model in models:
        comparison = calibrate(
            model,
            predictors(calibration),
            calibration.churn,
            predictors(validation),
            validation.churn,
        )
        probability = model.probabilities(predictors(validation))
        assert len(probability) == 20
        assert np.all((probability > 0) & (probability < 1))
        assert comparison[0]["method"] == "raw"
        assert model.calibration in {row["method"] for row in comparison}


def test_metrics_single_class_and_policy() -> None:
    y = np.array([0, 0, 1, 1])
    p = np.array([0.1, 0.3, 0.6, 0.9])
    result = metrics(y, p, p >= 0.7)
    assert result["roc_auc"] == result["average_precision"] == 1
    assert result["recall"] == 0.5 and result["specificity"] == 1
    assert result["brier"] == pytest.approx(0.0675)
    single = metrics(np.zeros(4), p, p > 0.7)
    assert single["roc_auc"] is None and single["average_precision"] is None
    frame = pd.DataFrame(
        {
            "customer_id": [4, 3, 2, 1],
            "cutoff": pd.Timestamp("2024-03-01"),
            "monthly_price": [20] * 4,
            "churn": y,
        }
    )
    assert prioritized(frame, np.ones(4), 0, 0.5).tolist() == [False, False, True, True]
    results = threshold_search(frame, p, 0.5, 1, 0.2)
    assert results.iloc[0].scenario_net == 6
    assert results.iloc[0].contacted == 2


def test_current_scoring_and_exposure(sample: pd.DataFrame) -> None:
    model = ChurnModel("Prevalence", {}, baseline=np.array([0.1]))
    current = sample.assign(churn=np.nan, monthly_price=20)
    scores = score_population(model, current, 0, 0.1)
    assert scores.prioritized.sum() == 10 and scores.customer_id.is_unique
    assert scores.mrr_exposure.sum() == pytest.approx(200)
    with pytest.raises(ValueError, match="unknown future"):
        score_population(model, sample, 0, 0.1)


def test_behavior_segmentation_reproducible_without_labels(
    sample: pd.DataFrame,
) -> None:
    a, table, _ = segment(sample)
    b, _, _ = segment(sample.assign(churn=1 - sample.churn, fake_risk=0.99))
    assert a.segment.equals(b.segment)
    assert table["cluster_selection"].selected.sum() == 1
    assert len(a) == len(sample)
