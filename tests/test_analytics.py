"""Hand-calculated boundary fixture and canonical reconciliation checks."""

from collections.abc import Iterator
from datetime import date
from importlib.resources import files
from pathlib import Path

import duckdb
import pytest

from customer_intelligence.analytics.queries import connect, prepare
from customer_intelligence.data.pipeline import build, generate


@pytest.fixture
def metrics() -> Iterator[duckdb.DuckDBPyConnection]:
    """Create three calendar months with partial exposure and exact-boundary cancellations."""
    with duckdb.connect() as con:
        con.execute(
            files("customer_intelligence.data").joinpath("schema.sql").read_text()
        )
        con.execute("""
            INSERT INTO customers VALUES (1, '2024-01-16', 'NA'), (2, '2024-02-01', 'NA'),
                (3, '2024-03-15', 'EMEA'), (4, '2024-01-01', 'APAC');
            INSERT INTO subscriptions VALUES
                (1, 1, '2024-01-16', '2024-03-01', 'basic', 19),
                (2, 2, '2024-02-01', NULL, 'pro', 49),
                (3, 3, '2024-03-15', NULL, 'team', 99),
                (4, 4, '2024-01-01', '2024-02-01', 'basic', 19);
            INSERT INTO transactions VALUES
                (1, 1, '2024-01-16', 19, 'paid'), (2, 4, '2024-01-01', 19, 'paid'),
                (3, 1, '2024-02-01', 19, 'failed'), (4, 2, '2024-02-01', 49, 'paid'),
                (5, 2, '2024-03-01', 49, 'paid'), (6, 3, '2024-03-15', 99, 'paid');
            INSERT INTO product_events VALUES
                (1, 1, '2024-01-16', 'session', NULL), (2, 1, '2024-01-31', 'search', 'desktop'),
                (3, 1, '2024-02-01', 'session', 'mobile'), (4, 2, '2024-03-01', 'export', 'desktop');
            INSERT INTO support_tickets VALUES
                (1, 1, '2024-01-30', 'technical'), (2, 1, '2024-02-01', 'billing');
            INSERT INTO churn_events VALUES (1, '2024-03-01'), (4, '2024-02-01');
            INSERT INTO experiment_assignments
                SELECT customer_id, 'onboarding_v1', acquired_on, 'control' FROM customers;
            CREATE SCHEMA raw;
            CREATE TABLE raw.product_events AS SELECT * FROM main.product_events
                UNION ALL SELECT * FROM main.product_events WHERE event_id = 1;
        """)
        prepare(con, date(2024, 1, 1), date(2024, 4, 1))
        yield con


def test_monthly_revenue_and_acquisition(metrics: duckdb.DuckDBPyConnection) -> None:
    assert metrics.sql("""
        SELECT acquisitions, cumulative_acquired, active_subscribers, beginning_mrr, new_mrr,
               churned_mrr, ending_mrr, arr, arpu, cash_collections, failed_amount, mrr_residual
        FROM monthly_metrics ORDER BY month
    """).fetchall() == [
        (2, 2, 1, 0, 38, 19, 19, 228, 19.0, 38, 0, 0),
        (1, 3, 1, 19, 49, 19, 49, 588, 49.0, 49, 19, 0),
        (1, 4, 2, 49, 99, 0, 148, 1776, 74.0, 148, 0, 0),
    ]
    assert metrics.sql("""
        SELECT churn_rate, retention_rate, payment_failure_rate, acquisition_growth
        FROM monthly_metrics ORDER BY month
    """).fetchall() == [
        (None, None, 0.0, None),
        (1.0, 0.0, 0.5, -0.5),
        (0.0, 1.0, 0.0, 0.0),
    ]
    assert metrics.sql("""
        SELECT active_subscribers, arpu, payment_failure_rate FROM monthly_segments
        WHERE plan = 'team' AND region = 'All' AND month = '2024-01-01'
    """).fetchone() == (0, None, None)


def test_retention_and_censoring(metrics: duckdb.DuckDBPyConnection) -> None:
    rows = metrics.sql("""
        SELECT cohort_month, lifecycle_month, cohort_size, at_risk, retained, retention_rate
        FROM cohort_retention WHERE plan = 'All' AND region = 'All' ORDER BY 1, 2
    """).fetchall()
    assert rows == [
        (date(2024, 1, 1), 0, 2, 2, 1, 0.5),
        (date(2024, 1, 1), 1, 2, 1, 0, 0.0),
        (date(2024, 1, 1), 2, 2, 0, 0, 0.0),
        (date(2024, 2, 1), 0, 1, 1, 1, 1.0),
        (date(2024, 2, 1), 1, 1, 1, 1, 1.0),
        (date(2024, 3, 1), 0, 1, 1, 1, 1.0),
    ]
    assert metrics.sql("""
        SELECT count(*) FROM cohort_retention
        WHERE cohort_month = '2024-03-01' AND lifecycle_month = 1
    """).fetchone() == (0,)


def test_point_in_time_and_zero_activity(metrics: duckdb.DuckDBPyConnection) -> None:
    assert metrics.sql("""
        SELECT customer_id, cutoff, prior_events, prior_exposure_days,
               prior_tickets, prior_failures, churn_next_month
        FROM churn_observations ORDER BY cutoff, customer_id
    """).fetchall() == [
        (1, date(2024, 2, 1), 2, 16, 1, 0, True),
        (2, date(2024, 3, 1), 0, 29, 0, 0, False),
    ]
    assert metrics.sql("""
        SELECT events, tickets, mau, zero_activity FROM monthly_metrics ORDER BY month
    """).fetchall() == [(2, 1, 1, 1), (1, 1, 1, 1), (1, 0, 1, 1)]


def test_join_and_source_reconciliation(metrics: duckdb.DuckDBPyConnection) -> None:
    assert metrics.sql("SELECT count(*) FROM customer_month").fetchone() == (6,)
    assert metrics.sql(
        "SELECT count(*) FROM analytical_reconciliation WHERE difference <> 0"
    ).fetchone() == (0,)
    assert metrics.sql(
        "SELECT removed_ingestion_rows FROM duplicate_reconciliation"
    ).fetchone() == (1,)


def test_generated_snapshot_reconciles(tmp_path: Path) -> None:
    config = Path(__file__).resolve().parents[1] / "config" / "small.toml"
    generate(tmp_path / "raw", config.read_bytes())
    build(tmp_path / "raw", tmp_path / "processed")
    with connect(tmp_path / "processed" / "customer_intelligence.duckdb") as con:
        assert con.sql("SELECT count(*) FROM monthly_metrics").fetchone() == (6,)
        assert con.sql("""
            SELECT count(*) FROM analytical_reconciliation WHERE difference <> 0
        """).fetchone() == (0,)
        assert con.sql("""
            SELECT count(*) FROM churn_observations WHERE horizon_end > '2024-07-01'
        """).fetchone() == (0,)
