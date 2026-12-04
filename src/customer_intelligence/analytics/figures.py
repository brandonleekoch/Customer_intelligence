"""Publication figures built from modest DuckDB aggregates."""

from collections.abc import Iterator

import duckdb
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, PercentFormatter

BLUE = "#27678a"
TEAL = "#087f73"
ORANGE = "#ab4f1d"
INK = "#203248"


def draw_figures(con: duckdb.DuckDBPyConnection) -> Iterator[tuple[str, Figure]]:
    """Yield twelve charts. SQL performs the large joins and aggregation."""
    sns.set_theme(
        style="whitegrid",
        context="notebook",
        rc={"axes.labelcolor": INK, "text.color": INK, "grid.alpha": 0.3},
    )
    monthly = con.sql("SELECT * FROM monthly_metrics ORDER BY month").df()
    for name, title, ylabel, series in (
        (
            "acquisition",
            "Monthly customer acquisition",
            "New customers",
            [("acquisitions", "New customers")],
        ),
        (
            "mrr",
            "Monthly recurring revenue",
            "Ending MRR (USD)",
            [("ending_mrr", "Ending MRR")],
        ),
        (
            "active_users",
            "Monthly active users",
            "Customers",
            [("mau", "Active users"), ("mau_rolling_3m", "Three-month average")],
        ),
        (
            "payment_failures",
            "Monthly payment failure rate",
            "Share of attempts",
            [("payment_failure_rate", "Failed attempts")],
        ),
        (
            "support",
            "Monthly support volume",
            "Tickets",
            [("tickets", "Support tickets")],
        ),
        (
            "cash_vs_mrr",
            "Cash collections and recurring revenue",
            "USD",
            [
                ("cash_collections", "Cash collected during month"),
                ("ending_mrr", "MRR at month close"),
            ],
        ),
    ):
        fig, ax = plt.subplots(figsize=(8, 3.5), layout="constrained")
        for (field, label), color in zip(series, (BLUE, ORANGE), strict=False):
            ax.plot(
                monthly.month,
                monthly[field],
                color=color,
                label=label,
                linewidth=2.2,
                marker="o",
                markersize=3,
            )
        set_calendar_axis(ax)
        ax.set(title=title, ylabel=ylabel, ylim=(0, None))
        if ylabel == "Share of attempts":
            ax.yaxis.set_major_formatter(PercentFormatter(1))
        elif "USD" in ylabel:
            ax.yaxis.set_major_formatter(
                FuncFormatter(lambda value, _: f"${value:,.0f}")
            )
        if len(series) > 1:
            ax.legend(frameon=False)
        yield name, fig

    cohort = con.sql("""
        SELECT cohort_month, lifecycle_month, retention_rate FROM cohort_retention
        WHERE plan = 'All' AND region = 'All'
    """).df()
    matrix = cohort.pivot(
        index="cohort_month", columns="lifecycle_month", values="retention_rate"
    )
    matrix.index = matrix.index.strftime("%Y-%m")
    fig, ax = plt.subplots(figsize=(9, 6), layout="constrained")
    if not matrix.empty:
        sns.heatmap(
            matrix,
            ax=ax,
            vmin=0,
            vmax=1,
            cmap="viridis",
            cbar_kws={"label": "Share retained", "format": PercentFormatter(1)},
            linewidths=0.15,
        )
    ax.set(
        title="Acquisition cohort retention at month close",
        xlabel="Calendar months since acquisition",
        ylabel="Acquisition cohort",
    )
    yield "cohort_retention", fig

    comparisons = con.sql("SELECT * FROM churn_comparisons").df()
    for name, dim, order in (
        ("churn_by_plan", "Plan", ["basic", "pro", "team"]),
        ("churn_by_engagement", "Prior engagement", ["0", "(0, 8)", "[8, 14)", "14+"]),
    ):
        view = (
            comparisons[comparisons.dimension == dim]
            .set_index("segment")
            .reindex(order)
        )
        fig, ax = plt.subplots(figsize=(7, 3.5), layout="constrained")
        bars = ax.bar(order, view.churn_rate, color=TEAL)
        ax.bar_label(
            bars,
            [f"{n:,.0f} obs." if np.isfinite(n) else "" for n in view.observations],
            padding=3,
            fontsize=8,
        )
        ax.margins(y=0.23)
        ax.set(
            title=f"Next-month churn by {dim.lower()}",
            ylabel="Share of eligible observations",
            xlabel="Prior events per 30 active days"
            if dim == "Prior engagement"
            else "Subscription plan",
        )
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        yield name, fig

    mix = con.sql(
        "SELECT event_type, sum(events) AS events FROM event_mix GROUP BY 1 ORDER BY 2 DESC"
    ).df()
    fig, ax = plt.subplots(figsize=(7, 3.5), layout="constrained")
    ax.barh(mix.event_type, mix.events, color=BLUE)
    ax.invert_yaxis()
    ax.set(title="Product events by feature", xlabel="Canonical events")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:,.0f}"))
    yield "event_distribution", fig

    correlation = correlations(con)
    fig, ax = plt.subplots(figsize=(7, 5.3), layout="constrained")
    if correlation.notna().to_numpy().any():
        sns.heatmap(
            correlation,
            ax=ax,
            vmin=-1,
            vmax=1,
            center=0,
            cmap="vlag",
            annot=True,
            fmt=".2f",
            square=True,
            cbar_kws={"label": "Pearson r"},
        )
    ax.set_title("Correlations in eligible monthly churn observations")
    yield "correlations", fig

    fig, ax = plt.subplots(figsize=(8, 3.5), layout="constrained")
    ax.bar(
        monthly.month,
        monthly.new_mrr,
        width=19,
        label="New recurring revenue",
        color=TEAL,
    )
    ax.bar(
        monthly.month,
        -monthly.churned_mrr,
        width=19,
        label="Recurring revenue canceled",
        color=ORANGE,
    )
    ax.axhline(0, color=INK, linewidth=0.75)
    ax.set(title="Monthly MRR movements", ylabel="Change in MRR (USD)")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"${value:,.0f}"))
    set_calendar_axis(ax)
    ax.legend(frameon=False)
    yield "mrr_movements", fig


def set_calendar_axis(ax: plt.Axes) -> None:
    """Use compact date labels for either generation profile."""
    locator = mdates.AutoDateLocator(minticks=4, maxticks=7)
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))


def correlations(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Return pairwise SQL correlations without pulling observation rows into Python."""
    fields = {
        "prior_events_per_30_days": "Events / 30 days",
        "prior_tickets": "Tickets",
        "prior_failures": "Failures",
        "tenure_month": "Tenure",
        "churn_next_month::INT": "Next-month churn",
    }
    expressions = [f"corr({left}, {right})" for left in fields for right in fields]
    values = con.execute(
        "SELECT " + ", ".join(expressions) + " FROM churn_observations"
    ).fetchone()
    labels = list(fields.values())
    matrix = np.array(values, dtype=float).reshape(len(labels), len(labels))
    matrix[~np.isfinite(matrix)] = np.nan
    return pd.DataFrame(matrix, index=labels, columns=labels)
