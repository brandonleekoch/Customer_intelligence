"""Generate reproducible portfolio figures from compact modeling tables."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.ticker import PercentFormatter

from customer_intelligence.analytics.figures import (
    BLUE,
    INK,
    ORANGE,
    TEAL,
    set_calendar_axis,
)

COLORS = [BLUE, ORANGE, TEAL, "#735c99", "#62666d", "#b24369"]


def render(output: Path) -> None:
    """Render test, explanation, segmentation and revenue scenario figures."""
    sns.set_theme(style="whitegrid", rc={"text.color": INK, "grid.alpha": 0.32})
    folder = output / "figures"
    folder.mkdir(parents=True, exist_ok=True)
    meta = json.loads((output / "model_metadata.json").read_text())
    current = json.loads((output / "current_summary.json").read_text())
    selected = meta["selected_model"]

    def read(name: str) -> pd.DataFrame:
        return pd.read_csv(output / "tables" / f"{name}.csv")

    def save(name: str, fig: plt.Figure) -> None:
        fig.savefig(folder / f"ml_{name}.png", dpi=150, facecolor="white")
        plt.close(fig)

    dates = read("monthly_prevalence")
    dates["cutoff"] = pd.to_datetime(dates.cutoff)
    fig, axes = plt.subplots(2, 1, figsize=(8, 5.5), layout="constrained", sharex=True)
    for (split, period), color in zip(
        dates.groupby("split", sort=False), COLORS, strict=False
    ):
        axes[0].bar(
            period.cutoff, period["size"], color=color, width=23, label=split.title()
        )
        axes[1].plot(
            period.cutoff, period["mean"], marker="o", markersize=3, color=color
        )
    axes[0].set(title="Chronological evaluation blocks", ylabel="Customer-cutoff rows")
    axes[0].legend(frameon=False, ncols=4, fontsize=8)
    axes[1].set(title="Observed next-month churn by cutoff", ylabel="Churn prevalence")
    axes[1].yaxis.set_major_formatter(PercentFormatter(1))
    set_calendar_axis(axes[1])
    save("split_and_prevalence", fig)

    model_metrics = read("model_metrics").query("split == 'test'")
    summary = {
        "selected_model": selected,
        "calibration": meta["calibration"],
        "policy_floor": meta["floor"],
        "current": current,
        "splits": json.loads(read("splits").to_json(orient="records")),
        "test_models": json.loads(
            model_metrics.loc[
                :,
                [
                    "model",
                    "roc_auc",
                    "average_precision",
                    "brier",
                    "log_loss",
                ],
            ].to_json(orient="records", double_precision=8)
        ),
        "segments": json.loads(
            read("segment_profiles").to_json(orient="records", double_precision=6)
        ),
    }
    (output / "portfolio_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.5), layout="constrained")
    for ax, field, title in zip(
        axes,
        ("roc_auc", "average_precision", "brier"),
        ("ROC-AUC", "Average precision", "Brier score ↓"),
        strict=True,
    ):
        ax.barh(model_metrics.model, model_metrics[field], color=BLUE)
        ax.set_title(title)
        ax.invert_yaxis()
        if field == "average_precision":
            ax.axvline(model_metrics.prevalence.iloc[0], color=ORANGE, linestyle=":")
    save("model_comparison", fig)

    for name, tbl, x, y, title in (
        ("roc", "test_roc", "fpr", "tpr", "ROC curves · untouched test"),
        (
            "precision_recall",
            "test_pr",
            "recall",
            "precision",
            "Precision–recall curves · untouched test",
        ),
    ):
        fig, ax = plt.subplots(figsize=(7, 4.1), layout="constrained")
        for (model, group), color in zip(
            read(tbl).groupby("model", sort=False), COLORS, strict=False
        ):
            # Thin only display geometry. Metrics use the complete ranking.
            group = group.iloc[
                np.unique(
                    np.r_[
                        np.arange(0, len(group), max(1, len(group) // 1600)),
                        len(group) - 1,
                    ]
                )
            ]
            ax.plot(group[x], group[y], color=color, label=model, linewidth=1.65)
        if name == "roc":
            ax.plot([0, 1], [0, 1], color=INK, alpha=0.5, linestyle=":")
            ax.set(xlabel="False positive rate", ylabel="True positive rate")
        else:
            ax.axhline(
                model_metrics.prevalence.iloc[0],
                color=INK,
                alpha=0.5,
                linestyle=":",
                label="Test prevalence",
            )
            ax.set(xlabel="Recall", ylabel="Precision", ylim=(0, 1))
        ax.set_title(title)
        ax.legend(frameon=False, fontsize=8)
        save(name, fig)

    operating = read("test_operating_metrics").iloc[0]
    fig, ax = plt.subplots(figsize=(5.8, 3.8), layout="constrained")
    matrix = np.array(
        [[operating.tn, operating.fp], [operating.fn, operating.tp]], dtype=int
    )
    sns.heatmap(
        matrix,
        annot=True,
        fmt=",d",
        cmap="Blues",
        cbar=False,
        ax=ax,
        xticklabels=["No outreach", "Outreach"],
        yticklabels=["Stayed", "Canceled"],
    )
    ax.set(
        title=f"{selected} · locked outreach policy",
        xlabel="Policy action",
        ylabel="Observed test outcome",
    )
    save("confusion", fig)

    fig, ax = plt.subplots(figsize=(7, 4.1), layout="constrained")
    calib = read("test_reliability")
    focus = calib.loc[calib.model.eq(selected)]
    for (label, group), color in zip(
        focus.groupby("method"), [BLUE, TEAL], strict=False
    ):
        ax.plot(
            group.mean_score,
            group.observed,
            marker="o",
            color=color,
            label=label.title(),
        )
    bound = max(0.12, focus[["mean_score", "observed"]].max().max()) * 1.08
    ax.plot([0, bound], [0, bound], linestyle=":", color=INK, alpha=0.6)
    ax.set(
        title=f"{selected} reliability · untouched test",
        xlabel="Mean predicted probability",
        ylabel="Observed churn share",
    )
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.legend(frameon=False)
    save("calibration", fig)

    top = read("test_top_k")
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), layout="constrained")
    axes[0].plot(top.capacity, top.recall_at_k, color=BLUE, marker="o", markersize=3)
    axes[0].plot([0, 1], [0, 1], linestyle=":", color=INK, alpha=0.55)
    axes[0].set(title="Cumulative gains", ylabel="Share of churners reached")
    axes[0].yaxis.set_major_formatter(PercentFormatter(1))
    axes[1].plot(top.capacity, top.lift, color=TEAL, marker="o", markersize=3)
    axes[1].axhline(1, linestyle=":", color=INK, alpha=0.55)
    axes[1].set(title="Lift over test prevalence", ylabel="Lift (×)")
    for ax in axes:
        ax.set_xlabel("Outreach capacity per cutoff")
        ax.xaxis.set_major_formatter(PercentFormatter(1))
    save("gains_and_lift", fig)

    threshold = read("validation_thresholds").sort_values("contacted")
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.5), layout="constrained")
    axes[0].plot(
        threshold.contacted,
        threshold.precision,
        color=BLUE,
        marker="o",
        label="Precision",
    )
    axes[0].plot(
        threshold.contacted, threshold.recall, color=ORANGE, marker="o", label="Recall"
    )
    axes[0].yaxis.set_major_formatter(PercentFormatter(1))
    axes[0].legend(frameon=False)
    axes[1].plot(threshold.contacted, threshold.scenario_net, color=TEAL, marker="o")
    axes[1].axhline(0, color=INK, linestyle=":")
    axes[1].set_ylabel("Hypothetical one-month net (USD)")
    for ax in axes:
        ax.set_xlabel("Validation outreach count")
    fig.suptitle("Threshold selection under a 10% per-month cap")
    save("threshold_tradeoffs", fig)

    permutation = read("permutation").head(12).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.5, 4.4), layout="constrained")
    ax.barh(
        permutation.feature,
        permutation.mean_ap_decrease,
        xerr=permutation.repeat_sd,
        color=BLUE,
    )
    ax.set(
        title=f"{selected} validation permutation importance",
        xlabel="Mean AP decrease · 3 repeats (error bars: SD)",
    )
    save("permutation", fig)

    shap_data = read("shap_beeswarm")
    fig, ax = plt.subplots(figsize=(8, 5.0), layout="constrained")
    rng = np.random.default_rng(2026)
    for i, (feature, group) in enumerate(shap_data.groupby("feature", sort=False)):
        colors = group.encoded_value.rank(pct=True)
        points = ax.scatter(
            group.shap_value,
            i + rng.uniform(-0.25, 0.25, len(group)),
            c=colors,
            cmap="coolwarm",
            vmin=0,
            vmax=1,
            s=8,
            alpha=0.6,
            linewidths=0,
        )
    names = shap_data.feature.unique()
    ax.set_yticks(np.arange(len(names)), names)
    ax.invert_yaxis()
    ax.axvline(0, color=INK, linewidth=0.8)
    ax.set(
        title="XGBoost SHAP summary · top encoded features",
        xlabel="Contribution to raw log-odds",
    )
    colorbar = fig.colorbar(
        points, ax=ax, ticks=[0.05, 0.95], label="Within-feature value rank"
    )
    colorbar.ax.set_yticklabels(["Low", "High"])
    save("shap_summary", fig)

    local = read("shap_local").head(9).iloc[::-1]
    dependence = read("shap_dependence")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), layout="constrained")
    axes[0].barh(
        local.feature,
        local.shap_value,
        color=np.where(local.shap_value.ge(0), ORANGE, BLUE),
    )
    axes[0].set(
        title=f"Local explanation · raw risk {meta['explanation']['local_raw_probability']:.1%}",
        xlabel="Contribution to raw log-odds",
    )
    axes[1].scatter(
        dependence.encoded_value, dependence.shap_value, color=TEAL, s=11, alpha=0.55
    )
    axes[1].set(
        title="SHAP dependence · validation sample",
        xlabel=dependence.feature.iloc[0],
        ylabel="Contribution to raw log-odds",
    )
    fig.suptitle("XGBoost explanation · predictive contributions")
    save("shap_local_and_dependence", fig)

    cluster = read("cluster_selection")
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), layout="constrained")
    axes[0].plot(
        cluster.k, cluster.silhouette, color=BLUE, marker="o", label="Silhouette"
    )
    axes[0].plot(
        cluster.k, cluster.mean_seed_ari, color=TEAL, marker="o", label="Mean seed ARI"
    )
    axes[0].legend(frameon=False)
    axes[1].plot(cluster.k, cluster.inertia, color=ORANGE, marker="o")
    axes[1].set_ylabel("Within-cluster squared distance")
    for ax in axes:
        ax.axvline(cluster.loc[cluster.selected, "k"].iloc[0], linestyle=":", color=INK)
        ax.set(xticks=cluster.k, xlabel="Cluster count")
    fig.suptitle("K-means model selection and stability")
    save("cluster_selection", fig)

    pca = read("cluster_pca")
    fig, ax = plt.subplots(figsize=(7.5, 4.5), layout="constrained")
    for (name, group), color in zip(pca.groupby("segment"), COLORS, strict=False):
        ax.scatter(
            group.pc1, group.pc2, color=color, s=11, alpha=0.55, label=f"Segment {name}"
        )
    ax.set(
        title="Current customer segments · PCA projection",
        xlabel="Principal component 1",
        ylabel="Principal component 2",
    )
    ax.legend(frameon=False, ncols=2)
    save("segments_pca", fig)

    profile = read("segment_profiles").set_index("segment")
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), layout="constrained")
    behavior = profile[
        ["event_rate", "tenure_days", "failure_rate_history", "ticket_rate"]
    ]
    standardized = (behavior - behavior.mean()) / behavior.std(ddof=0).replace(0, 1)
    sns.heatmap(
        standardized,
        cmap="vlag",
        center=0,
        annot=behavior,
        fmt=".2f",
        ax=axes[0],
        xticklabels=["Events/30d", "Tenure (days)", "Failure share", "Tickets/30d"],
        cbar_kws={"label": "Across-segment z-score"},
    )
    axes[0].set_title("Segment behavior · cell labels are means")
    axes[0].tick_params(axis="x", rotation=25)
    axes[1].barh(profile.index.astype(str), profile.expected_mrr_exposure, color=TEAL)
    axes[1].set(
        title="Expected exposure by segment",
        xlabel="Next-month recurring revenue (USD)",
        ylabel="Segment",
    )
    save("segment_profiles_and_exposure", fig)

    risk = read("current_risk_hist")
    fig, ax = plt.subplots(figsize=(7, 3.8), layout="constrained")
    ax.bar(
        risk.left,
        risk.customers,
        width=risk.right - risk.left,
        align="edge",
        color=BLUE,
    )
    if 0 < meta["floor"] < 1:
        ax.axvline(meta["floor"], color=ORANGE, linestyle=":", label="Validation floor")
        ax.legend(frameon=False)
    ax.set(
        title=f"Current risk scores · {current['customers']:,} customers",
        xlabel="Predicted next-month churn",
        ylabel="Customers",
    )
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    save("current_risk", fig)

    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6), layout="constrained")
    for ax, (cap, view) in zip(
        axes, read("outreach_scenarios").groupby("capacity"), strict=True
    ):
        grid = view.pivot(
            index="assumed_effectiveness",
            columns="cost_per_contact",
            values="one_month_net",
        )
        sns.heatmap(
            grid,
            cmap="vlag",
            center=0,
            annot=True,
            fmt=",.0f",
            cbar=False,
            ax=ax,
            yticklabels=[f"{v:.0%}" for v in grid.index],
        )
        ax.set(
            title=f"{cap:.0%} capacity",
            xlabel="Cost per customer (USD)",
            ylabel="Assumed effectiveness",
        )
    fig.suptitle("Hypothetical one-month net value (USD) · top-risk outreach")
    save("outreach_sensitivity", fig)
