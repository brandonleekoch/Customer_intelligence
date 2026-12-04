"""Build a stable, strictly point-in-time model matrix from the canonical snapshot."""

from importlib.resources import files
from pathlib import Path

import duckdb
import pandas as pd

from customer_intelligence.analytics.queries import connect

CATEGORICAL = ("plan", "region", "experiment_variant")
NUMERIC = (
    "monthly_price",
    "tenure_days",
    "exposure_days",
    "months_3m",
    "exposure_3m",
    "partial_month",
    "no_previous_month",
    "events_1m",
    "sessions_1m",
    "searches_1m",
    "exports_1m",
    "active_days",
    "event_rate",
    "zero_activity",
    "events_3m",
    "mean_event_rate_3m",
    "event_volatility_3m",
    "event_rate_change",
    "exports_change",
    "days_since_event",
    "failures_1m",
    "failures_3m",
    "failure_rate_history",
    "days_since_failure",
    "tickets_1m",
    "tickets_3m",
    "tickets_history",
    "billing_tickets",
    "technical_tickets",
    "onboarding_tickets",
    "days_since_ticket",
)
FEATURES = (*CATEGORICAL, *NUMERIC)


def materialize(con: duckdb.DuckDBPyConnection) -> None:
    """Create a temporary table on a connection prepared by the analytical layer."""
    con.execute(files(__package__).joinpath("churn.sql").read_text())


def build_features(database: Path, output: Path, config: Path | None = None) -> None:
    """Create separate labeled and inference Parquet snapshots."""
    output.mkdir(parents=True, exist_ok=True)
    with connect(database, config) as con:
        materialize(con)
        (duplicates,) = con.sql(
            "SELECT count(*) - count(DISTINCT (customer_id, cutoff)) FROM churn_features"
        ).fetchone()
        if duplicates:
            raise ValueError(f"Duplicate customer-cutoff rows: {duplicates}")
        for name, predicate in (("labeled", "IS NOT NULL"), ("current", "IS NULL")):
            con.execute(
                f"COPY (SELECT * FROM churn_features WHERE churn {predicate} ORDER BY cutoff, customer_id) "
                "TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",
                [str(output / f"{name}.parquet")],
            )


def read_features(path: Path) -> pd.DataFrame:
    """Read the narrow customer-cutoff matrix and check its modeling contract."""
    with duckdb.connect() as con:
        frame = con.read_parquet(str(path)).df()
    required = {"customer_id", "cutoff", "horizon_end", "churn", *FEATURES}
    if missing := required.difference(frame):
        raise ValueError(f"Missing feature fields: {sorted(missing)}")
    if frame.duplicated(["customer_id", "cutoff"]).any():
        raise ValueError("Feature data has duplicate customer-cutoff rows.")
    for field in ("cutoff", "horizon_end"):
        frame[field] = pd.to_datetime(frame[field])
    return frame
