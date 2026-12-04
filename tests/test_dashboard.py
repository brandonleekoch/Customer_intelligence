"""Check source contracts, bounded calculations and Streamlit application flows."""

from datetime import date

import duckdb
import numpy as np
import pandas as pd
import pytest
from scipy.special import expit
from streamlit.testing.v1 import AppTest

from customer_intelligence.data.pipeline import build, generate
from customer_intelligence.features.dataset import CATEGORICAL, NUMERIC
from customer_intelligence.models.local_explanations import logistic_contributions
from customer_intelligence.models.training import ChurnModel, fit_logistic, predictors
from dashboard.services.data import (
    DEMO,
    ROOT,
    DataIssue,
    Source,
    build_history,
    checked_stage,
    history,
    read_csv,
    version_of,
)
from dashboard.services.metrics import (
    cohort_slice,
    customer_slice,
    monthly_slice,
    outreach_case,
    power_case,
    scenario_case,
)
from dashboard.services.risk import contributions, customer, ranked_exposure, score_path

APP = ROOT / "dashboard/app.py"


@pytest.fixture(scope="module")
def demo():
    source = Source("demo", ROOT / "data", ROOT / "reports")
    return source, history(source)


@pytest.fixture(scope="module")
def local(tmp_path_factory):
    root = tmp_path_factory.mktemp("dashboard-canonical")
    generate(root / "raw", (ROOT / "config/small.toml").read_bytes())
    build(root / "raw", root / "processed")
    return Source("full", root, root / "reports")


def test_canonical_small_rollups_and_exposure(local):
    bundle = build_history(local.database, local.config)
    assert len(bundle["history"]) == 6
    assert bundle["history"].cash_collections.sum() == 20_203
    window = date(2024, 1, 1), date(2024, 6, 1)
    _, monthly = customer_slice(bundle, window)
    original = monthly_slice(bundle, window, "All", "All")
    np.testing.assert_array_equal(monthly.mau, original.mau)
    np.testing.assert_allclose(monthly.churn_rate, original.churn_rate, equal_nan=True)
    np.testing.assert_allclose(monthly.events_per_30_days, original.events_per_30_days)
    assert monthly.acquisitions.sum() == 160


def test_historical_filter_and_weighted_cohort(demo):
    _, data = demo
    window = date(2025, 10, 1), date(2025, 12, 1)
    finance = monthly_slice(data, window, "pro", "NA")
    assert len(finance) == 3 and finance.month.dt.month.tolist() == [10, 11, 12]
    np.testing.assert_allclose(
        finance.beginning_mrr + finance.new_mrr - finance.churned_mrr,
        finance.ending_mrr,
    )
    cells, customer_rows = customer_slice(data, window, "pro", "NA", "12+ months")
    assert cells.tenure.eq("12+ months").all()
    assert customer_rows.opening_subscribers.iloc[-1] > 0
    assert customer_rows.churn_rate.iloc[-1] == pytest.approx(
        cells.loc[cells.month.dt.month.eq(12)].opening_cancellations.sum()
        / customer_rows.opening_subscribers.iloc[-1]
    )
    assert customer_slice(data, window, "absent", "NA")[1].empty
    cohorts = cohort_slice(data, (date(2024, 1, 1), date(2024, 2, 1)), "pro", "NA")
    assert (cohorts.month >= cohorts.cohort_month).all()
    assert (cohorts.month <= pd.Timestamp("2024-02-01")).all()
    pivot = cohorts.pivot(
        index="cohort_month", columns="lifecycle_month", values="retention"
    )
    assert pd.isna(pivot.loc[pd.Timestamp("2024-02-01"), 1])
    assert cohorts.cohort_size.gt(0).all()


def test_contract_detection_and_cache_file_replacement(tmp_path):
    asset = tmp_path / "asset.csv"
    with pytest.raises(DataIssue, match="missing"):
        read_csv(asset, "value", "Test CSV")
    asset.write_text("other\n1\n")
    with pytest.raises(DataIssue, match="Missing fields"):
        read_csv(asset, "value", "Test CSV")
    asset.write_text("value\n1\n")
    old = version_of(asset)
    assert read_csv(asset, "value", "Test CSV").value.iat[0] == 1
    swapped = tmp_path / "changed.csv"
    swapped.write_text("value\n2\n")
    swapped.replace(asset)
    assert version_of(asset) != old
    assert read_csv(asset, "value", "Test CSV").value.iat[0] == 2


def test_reference_kpis_and_artifact_bindings(demo):
    source, data = demo
    assert data["history"].closing_subscribers.iat[-1] == 22_507
    assert data["history"].ending_mrr.iat[-1] == 806_533
    assert data["history"].cash_collections.sum() == 19_664_601
    assert checked_stage(source, data, "model")["current"]["cutoff"] == "2026-01-01"
    assert (
        checked_stage(source, data, "experiment")["populations"]["assigned"]["control"]
        == 25_127
    )
    assert checked_stage(source, data, "forecast")["issuance"] == "2026-01-01"
    wrong = {**data, "history": data["history"].copy()}
    wrong["history"].loc[0, "cash_collections"] = 0
    with pytest.raises(DataIssue, match="do not match"):
        checked_stage(source, wrong, "forecast")
    assert not list(DEMO.rglob("*.parquet"))
    assert not list(DEMO.rglob("*shap_beeswarm*"))


def test_calculators(demo):
    _, data = demo
    counts, power = power_case(0.50, 0.02, 10_000, 0.80, 0.05)
    assert counts == 9806 and power > 0.8
    net = outreach_case(4200, 2250, 1, 0.2)
    assert net == (840, -1410)
    scenario = scenario_case(data["plans"], 250, 0.048, 0.05, 60, 32, 12)
    assert scenario.ending_mrr.iloc[-1] == 528_107
    assert (
        scenario.opening_subscribers + scenario.acquisitions - scenario.cancellations
        == scenario.closing_subscribers
    ).all()
    assert (
        scenario.opening_mrr + scenario.new_mrr - scenario.churned_mrr
        == scenario.ending_mrr
    ).all()
    with pytest.raises(ValueError, match="at most 100"):
        scenario_case(data["plans"], 250, 0.048, 0.05, 80, 30, 12)


def test_read_only_risk_lookup_and_score_reconciliation(local):
    path = local.reports / "generated-ml/segmented_scores.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    cutoff = pd.Timestamp("2024-07-01")
    with duckdb.connect(str(local.database), read_only=True) as con:
        frame = con.execute(
            """
            SELECT s.customer_id, s.plan, c.region, s.monthly_price::DOUBLE AS monthly_price,
                   0.05 AS probability, 0.05 * s.monthly_price AS mrr_exposure, 1 AS segment
            FROM subscriptions s JOIN customers c USING (customer_id)
            WHERE s.started_at < ? AND coalesce(s.ended_at > ?, true)
        """,
            [cutoff, cutoff],
        ).df()
    frame["cutoff"] = cutoff
    with duckdb.connect() as con:
        con.register("scores", frame)
        con.execute("COPY scores TO ? (FORMAT PARQUET)", [str(path)])
    summary = {
        "cutoff": str(cutoff.date()),
        "customers": len(frame),
        "expected_mrr_exposure": frame.mrr_exposure.sum(),
    }
    assert score_path(local, summary) == path
    identifier = int(frame.customer_id.iloc[0])
    row = customer(
        path, path.parent / "unavailable.parquet", identifier, (version_of(path),)
    )
    assert row["mrr_exposure"] == pytest.approx(
        row["probability"] * row["monthly_price"]
    )
    assert (
        customer(path, path.parent / "unavailable.parquet", 999999, (version_of(path),))
        is None
    )
    assert ranked_exposure(path, 10, version_of(path))[0] == 10
    with pytest.raises(DataIssue, match="failed reconciliation"):
        score_path(local, {**summary, "expected_mrr_exposure": 0})


def test_logistic_local_labels_and_raw_log_odds(tmp_path):
    rng = np.random.default_rng(21)
    frame = pd.DataFrame({col: rng.normal(size=48) for col in NUMERIC})
    for col in CATEGORICAL:
        frame[col] = "reference"
    frame["cutoff"] = pd.Timestamp("2026-01-01")
    frame["customer_id"] = np.arange(len(frame))
    y = frame.tenure_days.gt(0).astype(int)
    selected = ChurnModel("Logistic Regression", {}, fit_logistic(predictors(frame), y))
    scores = frame[["customer_id", "cutoff"]].assign(
        probability=selected.probabilities(predictors(frame))
    )
    result = logistic_contributions(selected, frame, scores)
    assert (result.model == "Logistic Regression").all()
    totals = result.groupby("customer_id").log_odds_contribution.sum()
    np.testing.assert_allclose(
        expit(totals + result.intercept.iat[0]), scores.probability
    )
    file = tmp_path / "explanations.parquet"
    with duckdb.connect() as con:
        con.register("explained", result)
        con.execute("COPY explained TO ? (FORMAT PARQUET)", [str(file)])
    lookup = contributions(
        file, 3, frame.cutoff.iat[0], scores.probability.iat[3], version_of(file)
    )
    assert len(lookup) == 6 and "Other encoded features" in lookup.feature.to_list()
    assert contributions(file, 3, frame.cutoff.iat[0], 0.99, version_of(file)).empty


def run_app(monkeypatch, mode="demo"):
    monkeypatch.setenv("CI_DASHBOARD_MODE", mode)
    return AppTest.from_file(str(APP), default_timeout=90).run()


def navigate(app, page):
    return app.radio(key="nav").set_value(page).run()


def html_content(app) -> str:
    return " ".join(node.proto.body for node in app.get("html"))


def test_demo_startup_pages_and_cutoff(monkeypatch):
    app = run_app(monkeypatch)
    assert not app.exception and app.info[0].value.startswith("Portfolio demo")
    assert "$806,533" in html_content(app) and "$36,189" in html_content(app)
    app.selectbox(key="exec-month").set_value(date(2025, 11, 1)).run()
    assert "Latest cutoff only" in html_content(app) and "$36,189" not in html_content(
        app
    )
    for page, count_expected in (
        ("Customer analytics", 6),
        ("Revenue intelligence", 5),
        ("Statistical experimentation", 5),
        ("Machine learning", 8),
        ("Forecasting & planning", 6),
        ("Methodology", 0),
    ):
        navigate(app, page)
        assert not app.exception, page
        assert len(app.get("plotly_chart")) >= count_expected, page


def test_app_filters_and_scenario_reset(monkeypatch):
    app = navigate(run_app(monkeypatch), "Customer analytics")
    app.selectbox(key="customers-plan").set_value("pro")
    app.selectbox(key="customers-region").set_value("NA")
    app.select_slider(key="customers-window").set_range("Nov 2025", "Dec 2025").run()
    assert not app.exception
    app = navigate(app, "Forecasting & planning")
    assert "$528,107" in html_content(app)
    app.number_input(key="scenario-acquisitions").set_value(500)
    next(x for x in app.button if x.label == "Recalculate scenario").click().run()
    assert not app.exception and "$609,512" in html_content(app)
    app.button(key="scenario-reset").click().run()
    assert "$528,107" in html_content(app)


def test_missing_full_snapshot_and_optional_stage(monkeypatch, local, tmp_path):
    monkeypatch.setenv("CI_DASHBOARD_DATA", str(tmp_path))
    app = run_app(monkeypatch, "full")
    assert not app.exception and "missing" in app.warning[0].value
    monkeypatch.setenv("CI_DASHBOARD_DATA", str(local.data))
    monkeypatch.setenv("CI_DASHBOARD_REPORTS", str(tmp_path))
    app = run_app(monkeypatch, "full")
    assert not app.exception
    assert "Model artifact unavailable" in html_content(app)
    assert any("customer-intelligence-experiment" in x.value for x in app.get("code"))


def test_experiment_power_controls_do_not_change_observed_results(monkeypatch):
    app = navigate(run_app(monkeypatch), "Statistical experimentation")
    assert "+6.07 pp" in html_content(app) and "9,806" in html_content(app)
    next(
        widget for widget in app.slider if widget.label == "Target power (%)"
    ).set_value(90).run()
    assert "13,127" in html_content(app) and "+6.07 pp" in html_content(app)
    next(
        widget
        for widget in app.number_input
        if widget.label == "Assumed baseline conversion (%)"
    ).set_value(99.0).run()
    assert any("below 100%" in notice.value for notice in app.warning)
