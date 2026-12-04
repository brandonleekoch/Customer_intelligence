"""Bounded read-only queries for current synthetic customer scores."""

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import streamlit as st

from dashboard.services.data import DataIssue, Source, version_of

VERIFY = """
WITH scores AS (SELECT * FROM read_parquet(?)),
contracts AS (
    SELECT s.customer_id, s.plan, s.monthly_price, c.region
    FROM main.subscriptions s JOIN main.customers c USING (customer_id)
    WHERE started_at < ? AND coalesce(ended_at > ?, true)
)
SELECT count(s.customer_id), count(DISTINCT s.customer_id),
       count(*) FILTER (WHERE s.customer_id IS NULL OR c.customer_id IS NULL
          OR s.cutoff IS DISTINCT FROM ?::TIMESTAMP OR s.plan IS DISTINCT FROM c.plan
          OR s.region IS DISTINCT FROM c.region
          OR s.monthly_price IS DISTINCT FROM c.monthly_price OR s.probability IS NULL
          OR NOT s.probability BETWEEN 0 AND 1 OR s.mrr_exposure IS NULL
          OR abs(s.probability * c.monthly_price - s.mrr_exposure) > 0.00001
          OR (s.segment IS NULL OR s.segment < 1)),
       sum(s.mrr_exposure)
FROM scores s FULL OUTER JOIN contracts c USING (customer_id)
"""


@st.cache_data(show_spinner=False, max_entries=10)
def verify(database: Path, path: Path, cutoff: str, stamp: tuple) -> tuple:
    with duckdb.connect(str(database), read_only=True) as con:
        return con.execute(VERIFY, [str(path), cutoff, cutoff, cutoff]).fetchone()


def score_path(source: Source, summary: dict) -> Path:
    """Fail closed when the account artifact differs from the selected ledger."""
    path = source.reports / "generated-ml/segmented_scores.parquet"
    token = version_of(path)
    if not token:
        raise DataIssue(
            "Customer-level scores are missing. Regenerate the model and segmentation artifacts."
        )
    try:
        rows, unique, invalid, exposure = verify(
            source.database,
            path,
            summary["cutoff"],
            (version_of(source.database), token),
        )
        if (
            invalid
            or rows != unique
            or rows != summary["customers"]
            or not np.isclose(
                exposure, summary["expected_mrr_exposure"], rtol=0, atol=0.01
            )
        ):
            raise DataIssue(
                "Customer scores failed reconciliation to the selected snapshot."
            )
    except duckdb.Error:
        raise DataIssue(
            "Customer scores have an incompatible schema or could not be opened."
        ) from None
    return path


@st.cache_data(show_spinner=False, max_entries=35)
def customer(path: Path, features: Path, identifier: int, stamp: tuple) -> dict | None:
    """Read one synthetic ID, plus optional point-in-time context for the same cutoff."""
    with duckdb.connect() as con:
        row = con.execute(
            """
            SELECT customer_id, cutoff, plan, region, monthly_price, probability, mrr_exposure, segment
            FROM read_parquet(?) WHERE customer_id = ? LIMIT 2
        """,
            [str(path), identifier],
        ).df()
        if row.empty:
            return None
        record = row.iloc[0].to_dict()
        if version_of(features):
            details = con.execute(
                """
                SELECT tenure_days, events_1m, event_rate, failures_1m, tickets_1m, experiment_variant
                FROM read_parquet(?) WHERE customer_id = ? AND cutoff = ?
            """,
                [str(features), identifier, record["cutoff"]],
            ).df()
            if len(details) == 1:
                record.update(details.iloc[0].to_dict())
        return record


@st.cache_data(show_spinner=False, max_entries=35)
def contributions(
    path: Path, identifier: int, cutoff: pd.Timestamp, probability: float, stamp: tuple
) -> pd.DataFrame:
    """Load safe precomputed logistic contributions for an exact prediction."""
    with duckdb.connect() as con:
        return con.execute(
            """
            SELECT feature, log_odds_contribution, raw_probability, calibrated_probability
            FROM read_parquet(?) WHERE customer_id = ? AND cutoff = ?
              AND model = 'Logistic Regression' AND abs(calibrated_probability - ?) <= 0.000001
            ORDER BY abs(log_odds_contribution) DESC
        """,
            [str(path), identifier, cutoff, probability],
        ).df()


@st.cache_data(show_spinner=False, max_entries=25)
def ranked_exposure(path: Path, limit: int, stamp: tuple) -> tuple[int, float]:
    """Compute top-capacity exposure in DuckDB without exporting the scored population."""
    with duckdb.connect() as con:
        return con.execute(
            """
            SELECT count(*), coalesce(sum(mrr_exposure), 0) FROM (
                SELECT mrr_exposure FROM read_parquet(?)
                ORDER BY probability DESC, customer_id LIMIT ?
            )
        """,
            [str(path), limit],
        ).fetchone()
