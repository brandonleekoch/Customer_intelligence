"""Build temporary analytical relations on a canonical DuckDB connection."""

from datetime import date
from importlib.resources import files
from pathlib import Path

import duckdb

from customer_intelligence.data.pipeline import Settings

RESOURCES = files(__package__)


def prepare(con: duckdb.DuckDBPyConnection, start: date, end: date) -> None:
    """Build views and the customer-month aggregate for a complete calendar window."""
    if start.day != 1 or end.day != 1 or start >= end:
        raise ValueError(
            "Analysis requires a nonempty window of complete calendar months."
        )
    con.execute(
        "CREATE TEMP TABLE analysis_window AS SELECT ?::DATE window_start, ?::DATE window_end",
        [start, end],
    )
    inputs = {
        "main.customers": "customer_id, acquired_on, region",
        "main.subscriptions": "subscription_id, customer_id, started_at, ended_at, plan, monthly_price",
        "main.transactions": "subscription_id, billed_at, status, amount",
        "main.product_events": "event_id, customer_id, occurred_at, event_type, device",
        "main.support_tickets": "customer_id, opened_at, category",
        "main.experiment_assignments": "customer_id, experiment_id, assigned_at, variant",
        "main.churn_events": "customer_id, churned_at",
        "raw.product_events": "event_id",
    }
    for table, columns in inputs.items():
        try:
            con.execute(f"SELECT {columns} FROM {table} LIMIT 0")
        except duckdb.Error as exc:
            raise ValueError(f"Required analytical input {table}: {exc}") from exc
    invalid_dates = con.execute(
        """
        SELECT count(*) FROM main.customers WHERE acquired_on < ? OR acquired_on >= ?
        """,
        [start, end],
    ).fetchone()[0]
    if invalid_dates:
        raise ValueError(
            f"{invalid_dates} acquisitions fall outside the analysis window."
        )
    for resource in ("metrics.sql", "exploration.sql"):
        con.execute(RESOURCES.joinpath(resource).read_text())


def connect(database: Path, config: Path | None = None) -> duckdb.DuckDBPyConnection:
    """Open a read-only database and read the simulation calendar from the snapshot TOML."""
    config = config or database.parent.parent / "raw" / "generation.toml"
    settings = Settings.read(config.read_bytes())
    year, month = divmod(
        settings.start.year * 12 + settings.start.month - 1 + settings.months, 12
    )
    con = duckdb.connect(str(database), read_only=True)
    try:
        prepare(con, settings.start, date(year, month + 1, 1))
        customers = con.execute("SELECT count(*) FROM main.customers").fetchone()[0]
        if customers != settings.customers:
            raise ValueError(
                f"Config expects {settings.customers} customers, found {customers}."
            )
    except BaseException:
        con.close()
        raise
    return con
