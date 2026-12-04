"""Financial series preparation using the validated analytics calendar and stocks."""

import json
from importlib.resources import files
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from customer_intelligence.analytics.queries import connect

RESOURCE = files(__package__).joinpath("series.sql")
TARGETS = ("ending_mrr", "cash_collections")


def financial_history(
    con: duckdb.DuckDBPyConnection,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return full monthly and plan series after canonical and ledger reconciliation."""
    bad = con.sql(
        "SELECT metric, difference FROM analytical_reconciliation WHERE difference <> 0"
    ).fetchall()
    if bad:
        raise ValueError(f"Canonical totals did not reconcile: {bad}")
    con.execute(RESOURCE.read_text())
    monthly = con.sql("SELECT * FROM forecast_monthly ORDER BY month").df()
    plans = con.sql("SELECT * FROM forecast_plan ORDER BY month, plan").df()
    for frame in (monthly, plans):
        frame["month"] = pd.to_datetime(frame.month)
    validate_history(monthly, plans)
    return monthly, plans


def load_history(
    database: Path, config: Path | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Open a canonical snapshot read-only."""
    with connect(database, config) as con:
        return financial_history(con)


def validate_history(monthly: pd.DataFrame, plans: pd.DataFrame) -> None:
    """Verify complete months, consecutive stocks, and plan-level billing identities."""
    if monthly.empty:
        raise ValueError("No complete months available for forecasting.")
    expected = pd.date_range(monthly.month.iloc[0], periods=len(monthly), freq="MS")
    if not np.array_equal(monthly.month.to_numpy(), expected.to_numpy()):
        raise ValueError(
            "Financial calendar must contain one chronological row per complete month."
        )
    if (
        plans.duplicated(["month", "plan"]).any()
        or not plans.groupby("month").size().reindex(expected).eq(3).all()
    ):
        raise ValueError("Financial calendar requires one row per month and plan.")
    if not (
        monthly.opening_subscribers.add(monthly.acquisitions)
        .sub(monthly.cancellations)
        .eq(monthly.closing_subscribers)
        .all()
        and np.allclose(
            monthly.opening_mrr + monthly.new_mrr - monthly.churned_mrr,
            monthly.ending_mrr,
        )
        and np.array_equal(
            monthly.opening_subscribers.iloc[1:], monthly.closing_subscribers.iloc[:-1]
        )
        and np.allclose(monthly.opening_mrr.iloc[1:], monthly.ending_mrr.iloc[:-1])
    ):
        raise ValueError("Monthly subscriber or MRR movement failed reconciliation.")
    same = [
        "opening_subscribers",
        "closing_subscribers",
        "acquisitions",
        "cancellations",
        "payment_attempts",
        "failed_payments",
        "ending_mrr",
        "cash_collections",
        "failed_amount",
    ]
    if not (
        np.allclose(plans.groupby("month")[same].sum().reindex(expected), monthly[same])
        and (plans.cancellations == plans.opening_cancellations).all()
        and plans.cancellations.le(plans.opening_subscribers).all()
        and plans.failed_payments.between(0, plans.payment_attempts).all()
        and plans.payment_attempts.eq(
            plans.opening_subscribers + plans.acquisitions
        ).all()
        and np.allclose(plans.ending_mrr, plans.closing_subscribers * plans.price)
        and np.allclose(
            plans.cash_collections,
            (plans.payment_attempts - plans.failed_payments) * plans.price,
        )
        and np.allclose(plans.failed_amount, plans.failed_payments * plans.price)
    ):
        raise ValueError(
            "Plan-level counts, cash or MRR failed fixed-price reconciliation."
        )


def current_ml_reference(
    database: Path,
    directory: Path,
    issuance: pd.Timestamp,
    closing_count: int,
    closing_mrr: float,
) -> dict:
    """Verify an optional current-only ML exposure artifact against canonical subscriptions."""
    meta = json.loads((directory / "model_metadata.json").read_text())
    modeled_through = pd.Timestamp(meta["snapshot_test_end"]) + pd.offsets.MonthBegin()
    if modeled_through != issuance or pd.Timestamp(meta["training_end"]) >= issuance:
        raise ValueError("ML reference metadata does not match this issuance date.")
    with duckdb.connect(str(database), read_only=True) as con:
        scores = con.read_parquet(str(directory / "risk_scores.parquet"))
        con.register("forecast_ml_scores", scores.df())
        (discrepancies,) = con.execute(
            """
            WITH active AS (
                SELECT customer_id, monthly_price FROM main.subscriptions
                WHERE started_at < ? AND (ended_at IS NULL OR ended_at > ?)
            )
            SELECT count(*) FROM active a FULL JOIN forecast_ml_scores s USING (customer_id)
            WHERE a.customer_id IS NULL OR s.customer_id IS NULL
               OR s.cutoff IS DISTINCT FROM ?::TIMESTAMP
               OR a.monthly_price IS DISTINCT FROM s.monthly_price
               OR s.probability IS NULL OR NOT s.probability BETWEEN 0 AND 1
        """,
            [issuance, issuance, issuance],
        ).fetchone()
        rows, unique, mrr, exposure, churn = con.sql("""
            SELECT count(*), count(DISTINCT customer_id), sum(monthly_price),
                   sum(monthly_price * probability), sum(probability)
            FROM forecast_ml_scores
        """).fetchone()
    if (
        discrepancies
        or rows != unique
        or rows != closing_count
        or not np.isclose(mrr, closing_mrr)
    ):
        raise ValueError("ML scores do not reconcile to the current active population.")
    return {
        "issuance": str(issuance.date()),
        "customers": rows,
        "current_mrr": float(mrr),
        "expected_cancellations": float(churn),
        "expected_mrr_exposure": float(exposure),
        "scope": "current issuance only, excluded from forecast selection and scenario rates",
    }
