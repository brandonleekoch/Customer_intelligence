"""Consistently styled experiment figures derived from exported estimates."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.ticker import PercentFormatter
from statsmodels.stats.proportion import proportion_confint

from customer_intelligence.analytics.figures import BLUE, INK, ORANGE, TEAL


def save_figures(tables: dict[str, pd.DataFrame], output: Path) -> None:
    """Export ten small PNGs with decision thresholds, units and uncertainty."""
    output.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", rc={"text.color": INK, "grid.alpha": 0.35})

    def save(name: str, fig: plt.Figure) -> None:
        fig.savefig(output / f"experiment_{name}.png", dpi=150, facecolor="white")
        plt.close(fig)

    pop = tables["population"].iloc[0]
    fig, ax = plt.subplots(figsize=(6.5, 3.4), layout="constrained")
    bars = ax.bar(
        ["Control", "Treatment"], [pop.control, pop.treatment], color=[BLUE, TEAL]
    )
    ax.bar_label(bars, [f"{pop.control:,}", f"{pop.treatment:,}"], padding=4)
    ax.set(
        title="Randomized assignment",
        ylabel="Customers",
        ylim=(0, 1.15 * max(pop.control, pop.treatment, 1)),
    )
    save("allocation", fig)

    bal = tables["balance"].copy()
    bal["label"] = bal.covariate + " · " + bal.level
    fig, ax = plt.subplots(figsize=(8, max(4, len(bal) * 0.23)), layout="constrained")
    positions = np.arange(len(bal))
    ax.scatter(bal.smd, positions, color=BLUE)
    ax.set_yticks(positions, bal.label, fontsize=8)
    ax.invert_yaxis()
    ax.axvspan(-0.1, 0.1, color=TEAL, alpha=0.08)
    ax.axvline(0, color=INK, linewidth=0.8)
    ax.set(
        title="Balance at assignment",
        xlabel="Standardized difference (treatment − control)",
    )
    save("balance", fig)

    planning = tables["planning_curves"]
    for name, title, labels, ylabel in (
        (
            "mde",
            "Minimum detectable activation lift",
            ("mde_80", "mde_90"),
            "Absolute effect (percentage points)",
        ),
        (
            "power",
            "Power for a +2 percentage-point lift",
            ("power_at_2pp",),
            "Statistical power",
        ),
    ):
        fig, ax = plt.subplots(figsize=(8, 3.6), layout="constrained")
        for (base, group), color in zip(
            planning.groupby("baseline"), (BLUE, TEAL, ORANGE), strict=True
        ):
            for col in labels:
                caption = f"{base:.0%} baseline"
                if len(labels) == 2:
                    caption += ", 80% power" if col == "mde_80" else ", 90% power"
                ax.plot(
                    group.n_per_arm,
                    group[col],
                    color=color,
                    linestyle="--" if col == "mde_90" else "-",
                    label=caption,
                )
        if name == "power":
            for bound in (0.8, 0.9):
                ax.axhline(bound, color=INK, linewidth=0.6, linestyle=":")
            ax.set_ylim(0, 1.02)
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.set(title=title, xlabel="Customers per arm", ylabel=ylabel)
        ax.legend(frameon=False, fontsize=8, ncols=2)
        save(name, fig)

    effects = tables["effects"].set_index("outcome")
    row = effects.loc["activated"]
    fig, ax = plt.subplots(figsize=(6.5, 3.6), layout="constrained")
    for i, (group, color) in enumerate((("control", BLUE), ("treatment", TEAL))):
        n, count, value = row[f"n_{group}"], row[f"successes_{group}"], row[group]
        if n:
            lower, upper = proportion_confint(count, n, method="wilson")
            ax.bar(i, value, width=0.62, color=color)
            ax.errorbar(
                i, value, yerr=[[value - lower], [upper - value]], color=INK, capsize=5
            )
    ax.set_xticks(
        [0, 1], [f"Control (n={row.n_control:,})", f"Treatment (n={row.n_treatment:,})"]
    )
    ax.set(
        title="30-day activation by assignment",
        ylabel="Share with ≥5 session events",
        ylim=(0, 1.05),
    )
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    save("activation", fig)

    fig, ax = plt.subplots(figsize=(8, 3.4), layout="constrained")
    selected = effects.loc[
        ["activated", "retained_60", "retained_90", "any_ticket", "any_failure"]
    ]
    forest(
        ax,
        selected,
        [
            "Activation · 30d",
            "Retention · 60d",
            "Retention · 90d",
            "Any ticket · 30d",
            "Any failure · 30d",
        ],
    )
    ax.axvline(0.02, color=ORANGE, linestyle=":", label="Activation threshold (+2 pp)")
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("Absolute binary effects · 95% intervals")
    save("effects", fig)

    sub = tables["subgroups"]
    main = sub[sub.covariate.isin(["plan", "region"])]
    fig, axes = plt.subplots(1, 2, figsize=(13, 6.2), layout="constrained")
    for axis, view, title in (
        (axes[0], main, "Plan and region"),
        (axes[1], sub[sub.covariate.eq("cohort")], "Acquisition cohort"),
    ):
        forest(
            axis,
            view,
            [
                f"{r.level}  ·  n={r.n_control + r.n_treatment:,}"
                for r in view.itertuples()
            ],
        )
        axis.set_title(title)
    fig.suptitle("Exploratory activation effects by baseline subgroup")
    save("subgroups", fig)

    fig, (ax, risk_ax) = plt.subplots(
        2, 1, figsize=(8, 4.9), height_ratios=[5, 1], layout="constrained"
    )
    for color, group in zip((BLUE, TEAL), ("control", "treatment"), strict=True):
        data = tables["survival_curve"].query("variant == @group")
        if data.empty:
            continue
        time = np.r_[0, data.days]
        ax.step(
            time,
            np.r_[1, data.survival],
            where="post",
            label=group.title(),
            color=color,
        )
        ax.fill_between(
            time,
            np.r_[1, data.lower],
            np.r_[1, data.upper],
            step="post",
            color=color,
            alpha=0.14,
        )
    ax.set(
        title="Time from assignment to cancellation",
        ylabel="Kaplan–Meier survival",
        xlabel="Elapsed days",
        ylim=(0, 1.04),
    )
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.legend(frameon=False)
    risk = tables["survival_at_days"].pivot(
        index="variant", columns="days", values="at_risk"
    )
    risk_ax.axis("off")
    risk_ax.table(
        cellText=[[f"{v:,}" for v in row] for row in risk.to_numpy()],
        rowLabels=risk.index.str.title(),
        colLabels=[f"Day {d}" for d in risk.columns],
        loc="center",
        cellLoc="center",
    )
    risk_ax.set_title("Customers at risk just before landmark", fontsize=9)
    save("survival", fig)

    draws = tables["bootstrap_events"].effect
    fig, ax = plt.subplots(figsize=(7, 3.6), layout="constrained")
    if not draws.empty:
        ax.hist(draws, bins=28, color=BLUE, alpha=0.85)
        for bound in draws.quantile([0.025, 0.975]):
            ax.axvline(bound, color=ORANGE, linestyle="--", linewidth=1.2)
    ax.set(
        title="Bootstrap distribution of the 30-day mean event effect",
        xlabel="Additional events per assigned customer",
        ylabel="Resamples",
    )
    save("bootstrap", fig)

    financial = (
        tables["business_impact"].loc[lambda x: x.metric.str.startswith("Net")].copy()
    )
    financial["cost"] = financial.metric.str.extract(r"\$(\d+\.\d+)").astype(float)
    fig, ax = plt.subplots(figsize=(7, 3.6), layout="constrained")
    ax.plot(financial.cost, financial.estimate.astype(float), color=TEAL, marker="o")
    ax.fill_between(
        financial.cost,
        financial.lower.astype(float),
        financial.upper.astype(float),
        color=TEAL,
        alpha=0.2,
    )
    ax.axhline(0, color=INK, linewidth=0.8)
    ax.set(
        title="Illustrative rollout contribution · 10,000 customers",
        xlabel="Cost per assigned customer (USD)",
        ylabel="Net one-month contribution (USD)",
    )
    save("impact", fig)


def forest(ax: plt.Axes, data: pd.DataFrame, labels: list[str]) -> None:
    """Draw absolute effect intervals and keep a row visible when an arm is missing."""
    for y, r in enumerate(data.itertuples()):
        if pd.notna(r.effect) and pd.notna(r.lower) and pd.notna(r.upper):
            ax.errorbar(
                100 * r.effect,
                y,
                xerr=[[100 * (r.effect - r.lower)], [100 * (r.upper - r.effect)]],
                fmt="o",
                color=BLUE,
                capsize=3,
            )
    ax.set_yticks(np.arange(len(labels)), labels, fontsize=8)
    ax.invert_yaxis()
    ax.axvline(0, color=INK, linewidth=0.8)
    ax.set_xlabel("Treatment − control (percentage points)")
