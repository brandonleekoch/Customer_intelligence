"""Export reproducible exploratory datasets, metrics and figures."""

import argparse
import json
import logging
from pathlib import Path

import duckdb

from customer_intelligence.analytics.queries import connect

LOGGER = logging.getLogger(__name__)
DATASETS = {
    "monthly_metrics": "month",
    "monthly_segments": "month, plan, region",
    "cohort_retention": "cohort_month, plan, region, lifecycle_month",
    "event_mix": "month, event_type",
    "support_mix": "month, category",
    "engagement_by_tenure": "lifecycle_month",
    "usage_by_calendar_month": "month_of_year",
    "observed_lifetimes": "plan, observed_cancellation",
    "lifetime_distribution": "bin_start_days, observed_cancellation",
    "pre_churn_usage": "months_before_churn DESC",
    "engagement_distribution": "customer_months",
    "high_usage_cases": "volume_rank, customer_id, month",
    "data_profile": "dataset",
    "missingness": "field",
    "duplicate_reconciliation": "canonical_rows",
    "churn_comparisons": "dimension, segment",
    "analytical_reconciliation": "metric",
}


def summarize(con: duckdb.DuckDBPyConnection) -> dict[str, object]:
    """Collect a compact business summary using the closing snapshot."""
    result = {}
    for label, query in {
        "period_totals": """
            SELECT count(*) AS months, sum(acquisitions) AS acquired, sum(cancellations) AS churned,
                   sum(cash_collections)::DOUBLE AS cash_collections, sum(events) AS product_events,
                   sum(tickets) AS support_tickets, sum(failed_amount)::DOUBLE AS failed_amount,
                   sum(failed_attempts) / nullif(sum(payment_attempts), 0) AS payment_failure_rate
            FROM monthly_metrics
        """,
        "latest_month": """
            SELECT month, active_subscribers, mau, zero_activity,
                   ending_mrr::DOUBLE AS ending_mrr, arr::DOUBLE AS arr, arpu,
                   cash_collections::DOUBLE AS cash_collections, churn_rate
            FROM monthly_metrics ORDER BY month DESC LIMIT 1
        """,
        "data_quality": "SELECT * FROM duplicate_reconciliation",
        "point_in_time": """
            SELECT count(*) AS observations, count(DISTINCT customer_id) AS customers,
                   count(*) FILTER (WHERE churn_next_month) AS outcomes
            FROM churn_observations
        """,
    }.items():
        cursor = con.execute(query)
        names = [column[0] for column in cursor.description]
        result[label] = dict(zip(names, cursor.fetchone(), strict=True))
    return result


def export_analysis(database: Path, output: Path, config: Path | None = None) -> None:
    """Verify the snapshot and export tables and figures without modifying the database."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from customer_intelligence.analytics.figures import correlations, draw_figures

    with connect(database, config) as con:
        differences = con.sql(
            "SELECT * FROM analytical_reconciliation WHERE difference <> 0"
        ).fetchall()
        if differences:
            raise ValueError(f"Analytical totals do not reconcile: {differences}")
        tables = output / "tables"
        figures = output / "figures"
        tables.mkdir(parents=True, exist_ok=True)
        figures.mkdir(parents=True, exist_ok=True)
        for dataset, sort in DATASETS.items():
            con.execute(
                f"COPY (SELECT * FROM {dataset} ORDER BY {sort}) TO ? (HEADER, FORMAT CSV)",
                [str(tables / f"{dataset}.csv")],
            )
        con.execute(
            """
            COPY (SELECT * FROM churn_observations ORDER BY cutoff, customer_id)
            TO ? (FORMAT PARQUET, COMPRESSION ZSTD)
        """,
            [str(tables / "churn_observations.parquet")],
        )
        correlations(con).to_csv(tables / "correlations.csv")
        summary = summarize(con)
        (output / "summary.json").write_text(
            json.dumps(summary, default=str, indent=2) + "\n"
        )
        write_evidence(con, output / "computed_evidence.md")
        for name, figure in draw_figures(con):
            figure.savefig(figures / f"{name}.png", dpi=150, facecolor="white")
            plt.close(figure)
        LOGGER.info(
            "Exported tables, twelve figures and computed evidence to %s", output
        )


def write_evidence(con: duckdb.DuckDBPyConnection, target: Path) -> None:
    """Generate a compact Markdown evidence report from actual query results."""
    summary = summarize(con)
    lines = ["# Computed synthetic evidence", ""]
    for name, metrics in summary.items():
        lines.extend([f"## {name.replace('_', ' ').title()}", ""])
        for metric, value in metrics.items():
            if isinstance(value, float):
                value = f"{value:.2%}" if "rate" in metric else f"{value:,.2f}"
            elif isinstance(value, int):
                value = f"{value:,}"
            lines.append(f"- {metric.replace('_', ' ').capitalize()} — {value}")
        lines.append("")
    lines.extend(
        [
            "## Next-month churn comparisons",
            "",
            "| Dimension | Segment | Observations | Churn rate |",
            "|---|---|---:|---:|",
        ]
    )
    for dimension, segment, count, _, rate in con.sql(
        "SELECT * FROM churn_comparisons ORDER BY dimension, segment"
    ).fetchall():
        lines.append(f"| {dimension} | {segment} | {count:,} | {rate:.2%} |")
    target.write_text("\n".join(lines) + "\n")


def main() -> None:
    """Run analytics on a canonical snapshot."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        type=Path,
        default=Path("data/processed/customer_intelligence.duckdb"),
    )
    parser.add_argument("--output", type=Path, default=Path("reports/generated"))
    parser.add_argument(
        "--config",
        type=Path,
        help="Generation TOML, inferred from sibling raw/ by default",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        export_analysis(args.database, args.output, args.config)
    except (duckdb.Error, OSError, ValueError) as exc:
        parser.exit(1, f"Analysis failed: {exc}\n")
