"""Extract one canonical record per customer randomized at acquisition."""

from datetime import date
from importlib.resources import files
from pathlib import Path

import duckdb
import pandas as pd

from customer_intelligence.data.pipeline import Settings

OUTCOMES = files(__package__).joinpath("outcomes.sql")


def outcomes(con: duckdb.DuckDBPyConnection, start: date, end: date) -> pd.DataFrame:
    """Validate the assignment population and collect bounded customer-level outcomes."""
    if start >= end:
        raise ValueError("Experiment observation window must have positive length.")
    con.execute(
        "CREATE OR REPLACE TEMP TABLE experiment_window AS SELECT ?::DATE AS observation_end",
        [end],
    )
    anomalies = con.execute(
        """
        SELECT c.customer_id, count(a.customer_id) AS assignments
        FROM main.customers c
        LEFT JOIN main.experiment_assignments a
          ON c.customer_id = a.customer_id AND a.experiment_id = 'onboarding_v1'
        LEFT JOIN main.subscriptions s ON s.customer_id = c.customer_id
        GROUP BY c.customer_id
        HAVING assignments <> 1 OR count(s.subscription_id) <> 1
           OR bool_or(a.variant IS NULL OR a.variant NOT IN ('control', 'treatment')
                   OR a.assigned_at IS DISTINCT FROM c.acquired_on::TIMESTAMP
                   OR a.assigned_at IS DISTINCT FROM s.started_at
                   OR a.assigned_at < ? OR a.assigned_at >= ?
                   OR s.ended_at <= a.assigned_at OR s.ended_at > ?)
        ORDER BY c.customer_id LIMIT 5
        """,
        [start, end, end],
    ).fetchall()
    if anomalies:
        raise ValueError(
            f"Invalid onboarding assignment, dates or subscription: {anomalies}"
        )
    frame = con.execute(OUTCOMES.read_text()).df()
    if not frame.customer_id.is_unique:
        raise ValueError("Duplicate customer after outcome extraction.")
    return frame


def load(database: Path, config: Path | None = None) -> pd.DataFrame:
    """Load the matching snapshot and its explicitly configured observation horizon."""
    config = config or database.parent.parent / "raw" / "generation.toml"
    settings = Settings.read(config.read_bytes())
    year, month = divmod(
        settings.start.year * 12 + settings.start.month - 1 + settings.months, 12
    )
    with duckdb.connect(str(database), read_only=True) as con:
        frame = outcomes(con, settings.start, date(year, month + 1, 1))
    if len(frame) != settings.customers:
        raise ValueError(
            f"Expected {settings.customers} assignments, found {len(frame)}."
        )
    return frame
