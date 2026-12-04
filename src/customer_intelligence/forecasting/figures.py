"""Portfolio plots for financial history, forecasts and conditional scenarios."""

import json
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.ticker import FuncFormatter

from customer_intelligence.analytics.figures import (
    BLUE,
    INK,
    ORANGE,
    TEAL,
    set_calendar_axis,
)

NAMES = {"ending_mrr": "Ending MRR", "cash_collections": "Cash collections"}
COLORS = {"downside": ORANGE, "base": BLUE, "upside": TEAL}
USD = FuncFormatter(lambda value, _: f"${value / 1000:,.0f}k")


def render(output: Path) -> None:
    """Draw report figures from the CLI exports, skipping unavailable diagnostics."""
    settings = json.loads((output / "model_metadata.json").read_text())
    folder = output / "figures"
    folder.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", rc={"text.color": INK, "grid.alpha": 0.32})

    def read(name: str) -> pd.DataFrame:
        try:
            return pd.read_csv(output / f"{name}.csv")
        except pd.errors.EmptyDataError:
            return pd.DataFrame()

    def save(name: str, figure: plt.Figure) -> None:
        figure.savefig(folder / f"forecast_{name}.png", dpi=150, facecolor="white")
        plt.close(figure)

    history = read("historical_monthly")
    history["month"] = pd.to_datetime(history.month)
    fig, ax = plt.subplots(figsize=(8, 3.7), layout="constrained")
    for (target, label), color in zip(NAMES.items(), (BLUE, TEAL), strict=True):
        ax.plot(history.month, history[target], color=color, label=label, linewidth=2.1)
    ax.set(
        title="Observed recurring revenue and collected cash",
        ylabel="USD per reporting month",
        ylim=(0, None),
    )
    ax.yaxis.set_major_formatter(USD)
    ax.legend(frameon=False)
    set_calendar_axis(ax)
    save("revenue_history", fig)

    fig, ax = plt.subplots(figsize=(8, 3.7), layout="constrained")
    ax.bar(
        history.month - pd.Timedelta(days=5),
        history.acquisitions,
        width=9,
        color=TEAL,
        label="Acquisitions",
    )
    ax.bar(
        history.month + pd.Timedelta(days=5),
        history.cancellations,
        width=9,
        color=ORANGE,
        label="Cancellations",
    )
    ax.set(title="Observed customer movement", ylabel="Customers per month")
    set_calendar_axis(ax)
    ax.legend(frameon=False)
    save("customer_movements", fig)

    diagnostics = read("autocorrelation")
    if not diagnostics.empty:
        fig, axes = plt.subplots(2, 2, figsize=(10, 5.8), layout="constrained")
        for i, (target, name) in enumerate(NAMES.items()):
            for j, statistic in enumerate(("acf", "pacf")):
                ax = axes[i, j]
                rows = diagnostics.loc[
                    diagnostics.target.eq(target) & diagnostics.lag.gt(0)
                ]
                for form, group in rows.groupby("form"):
                    ax.plot(
                        group.lag,
                        group[statistic],
                        marker="o",
                        label=form.title(),
                        markersize=4,
                    )
                ax.axhline(0, color=INK, linewidth=0.7)
                ax.set(
                    title=f"{name} · {statistic.upper()}",
                    xlabel="Lag in months",
                    ylim=(-1, 1),
                )
        axes[0, 0].legend(frameon=False, fontsize=8)
        save("autocorrelation", fig)

    design = read("backtest_design")
    if not design.empty:
        design["issuance"] = pd.to_datetime(design.issuance)
        design["target_month"] = pd.to_datetime(design.target_month)
        fig, ax = plt.subplots(figsize=(8, 4.3), layout="constrained")
        origins = sorted(design.issuance.unique())
        for i, date in enumerate(origins):
            group = design.loc[design.issuance.eq(date)]
            color = BLUE if group.block.iloc[0] == "validation" else ORANGE
            ax.hlines(i, date, group.target_month.max(), color=color, alpha=0.55)
            ax.scatter(group.target_month, np.full(len(group), i), color=color, s=15)
        ax.set_yticks(
            np.arange(len(origins)), pd.DatetimeIndex(origins).strftime("%b %Y")
        )
        ax.invert_yaxis()
        ax.set(
            title="Rolling origins and observable target months",
            ylabel="Forecast issuance",
            xlabel="Target month",
        )
        set_calendar_axis(ax)
        ax.scatter([], [], color=BLUE, label="Validation")
        ax.scatter([], [], color=ORANGE, label="Holdout")
        ax.legend(frameon=False)
        save("rolling_origins", fig)

    metrics = read("forecast_metrics")
    if not metrics.empty:
        comparison = metrics.loc[metrics.block.eq("validation") & metrics.horizon.eq(1)]
        if not comparison.empty:
            fig, axes = plt.subplots(1, 2, figsize=(10, 4.5), layout="constrained")
            for ax, (target, name) in zip(axes, NAMES.items(), strict=True):
                rows = comparison.loc[comparison.target.eq(target)].sort_values("mae")
                ax.barh(rows.model, rows.mae, color=np.where(rows.selected, TEAL, BLUE))
                ax.invert_yaxis()
                ax.xaxis.set_major_formatter(USD)
                ax.set(title=name, xlabel="MAE (USD)")
            fig.suptitle("One-month validation error by model")
            save("model_comparison", fig)

        errors = metrics.loc[
            metrics.block.eq("holdout")
            & metrics.selected
            & metrics.horizon.isin([1, 3, 6])
        ]
        if not errors.empty:
            fig, ax = plt.subplots(figsize=(7.8, 3.7), layout="constrained")
            for (target, rows), color in zip(
                errors.groupby("target"), [TEAL, BLUE], strict=False
            ):
                ax.plot(
                    rows.horizon, rows.mae, color=color, marker="o", label=NAMES[target]
                )
                for row in rows.itertuples():
                    ax.annotate(
                        f"n={row.origins}",
                        (row.horizon, row.mae),
                        textcoords="offset points",
                        xytext=(3, 7),
                        fontsize=8,
                    )
            ax.set(
                title="Selected-model holdout error by forecast horizon",
                xlabel="Months ahead",
                ylabel="MAE (USD)",
                xticks=sorted(errors.horizon.unique()),
            )
            ax.yaxis.set_major_formatter(USD)
            ax.legend(frameon=False)
            save("horizon_errors", fig)

    backtest = read("backtest_predictions")
    if not backtest.empty:
        fig, axes = plt.subplots(
            2, 1, figsize=(8, 5.4), layout="constrained", sharex=True
        )
        for ax, (target, name) in zip(axes, NAMES.items(), strict=True):
            rows = backtest.loc[
                backtest.target.eq(target)
                & backtest.model.eq(settings["selected_models"][target])
                & backtest.horizon.eq(1)
                & backtest.status.eq("ok")
            ].copy()
            rows["target_month"] = pd.to_datetime(rows.target_month)
            for block, group in rows.groupby("block"):
                ax.bar(
                    group.target_month,
                    group.actual - group.prediction,
                    width=18,
                    color=BLUE if block == "validation" else ORANGE,
                    label=block.title(),
                )
            ax.axhline(0, color=INK, linewidth=0.8)
            ax.yaxis.set_major_formatter(USD)
            ax.set(title=f"{name} · actual minus forecast", ylabel="Error (USD)")
        axes[0].legend(frameon=False)
        set_calendar_axis(axes[1])
        save("residuals", fig)

    forward = read("forward_forecasts")
    forward["target_month"] = pd.to_datetime(forward.target_month)
    fig, axes = plt.subplots(2, 1, figsize=(9, 6.0), layout="constrained", sharex=True)
    for ax, (target, name) in zip(axes, NAMES.items(), strict=True):
        rows = forward.loc[forward.target.eq(target) & forward.status.eq("ok")]
        observed = history.tail(12)
        ax.plot(
            observed.month, observed[target], color=INK, label="Observed", linewidth=1.8
        )
        ax.plot(
            rows.target_month,
            rows.prediction,
            marker="o",
            markersize=3,
            color=BLUE,
            label="Point forecast",
        )
        for level, alpha in ((95, 0.13), (80, 0.24)):
            ax.fill_between(
                rows.target_month,
                rows[f"lower_{level}"],
                rows[f"upper_{level}"],
                color=BLUE,
                alpha=alpha,
                label=f"{level}% approximate interval",
            )
        ax.axvline(
            pd.Timestamp(settings["issuance"]), color=INK, linestyle=":", alpha=0.6
        )
        ax.yaxis.set_major_formatter(USD)
        ax.set(title=f"{name} · {settings['selected_models'][target]}", ylabel="USD")
    axes[0].legend(ncols=2, frameon=False, fontsize=8)
    set_calendar_axis(axes[1])
    save("prediction_intervals", fig)

    paths = read("scenario_projections")
    paths["month"] = pd.to_datetime(paths.month)
    fig, axes = plt.subplots(
        2, 1, figsize=(8.5, 5.8), layout="constrained", sharex=True
    )
    driver = read("historical_driver_outlook")
    for ax, (target, name) in zip(axes, NAMES.items(), strict=True):
        ax.plot(
            history.month.tail(6), history[target].tail(6), color=INK, label="Observed"
        )
        for scenario, rows in paths.groupby("scenario", sort=False):
            ax.plot(
                rows.month, rows[target], color=COLORS[scenario], label=scenario.title()
            )
        ax.plot(
            pd.to_datetime(driver.month),
            driver[target],
            linestyle=":",
            color=INK,
            label="Trailing-rate driver benchmark",
        )
        ax.set(title=name, ylabel="USD")
        ax.yaxis.set_major_formatter(USD)
    axes[0].legend(frameon=False, ncols=3, fontsize=8)
    set_calendar_axis(axes[1])
    save("driver_scenarios", fig)

    with duckdb.connect() as con:
        samples = con.read_parquet(str(output / "simulation_landmarks.parquet")).df()
    samples = samples.loc[samples.horizon.eq(12)]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.0), layout="constrained")
    for ax, (target, label) in zip(
        axes,
        (
            ("ending_mrr", "Month-12 MRR"),
            ("cumulative_cash", "12-month cumulative cash"),
        ),
        strict=True,
    ):
        for scenario, values in samples.groupby("scenario", sort=False):
            ax.hist(
                values[target],
                bins=32,
                density=True,
                histtype="step",
                linewidth=1.65,
                color=COLORS[scenario],
                label=scenario.title(),
            )
        ax.set(title=label, xlabel="USD", ylabel="Conditional density")
        ax.xaxis.set_major_formatter(USD)
    axes[0].axvline(625_000, color=INK, linestyle=":", label="Hypothetical target")
    axes[0].legend(frameon=False, fontsize=8)
    save("simulation_distribution", fig)

    change = read("sensitivity")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.0), layout="constrained")
    for ax, (metric, title) in zip(
        axes,
        (
            ("ending_mrr_change", "Month-12 MRR"),
            ("cumulative_cash_change", "12-month cumulative cash"),
        ),
        strict=True,
    ):
        grid = change.pivot(index="factor", columns="requested_change", values=metric)
        names = grid.index
        y = np.arange(len(names))
        for sign, color in ((-1, ORANGE), (1, TEAL)):
            part = (
                change.loc[np.sign(change.requested_change).eq(sign)]
                .set_index("factor")
                .reindex(names)
            )
            ax.barh(
                y + sign * 0.17,
                part[metric],
                height=0.32,
                color=color,
                label="Decrease input" if sign < 0 else "Increase input",
            )
        ax.set_yticks(y, names)
        ax.axvline(0, color=INK, linewidth=0.8)
        ax.xaxis.set_major_formatter(USD)
        ax.set(title=title, xlabel="Change versus base (USD)")
    axes[0].legend(frameon=False, fontsize=8)
    save("sensitivity", fig)
