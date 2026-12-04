"""Operational thresholds, discrimination, uncertainty and subgroup diagnostics."""

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

from customer_intelligence.models.training import SEED, calibration_metrics


def prioritized(
    rows: pd.DataFrame, p: np.ndarray, floor: float, capacity: float
) -> np.ndarray:
    """Use a deterministic per-cutoff capacity cap and an optional probability floor."""
    order = pd.DataFrame(
        {
            "cutoff": rows.cutoff.to_numpy(),
            "id": rows.customer_id.to_numpy(),
            "score": p,
            "position": np.arange(len(rows)),
        }
    ).sort_values(["cutoff", "score", "id"], ascending=[True, False, True])
    groups = order.groupby("cutoff", sort=False)
    count = np.floor(groups.score.transform("size") * capacity)
    eligible = order.score.ge(floor) & groups.cumcount().lt(count)
    flags = np.zeros(len(rows), dtype=bool)
    flags[order.loc[eligible, "position"]] = True
    return flags


def metrics(y: np.ndarray | pd.Series, p: np.ndarray, flags: np.ndarray) -> dict:
    """Handle unavailable discrimination when an evaluation group has a single class."""
    y = np.asarray(y, dtype=int)
    tn, fp, fn, tp = confusion_matrix(y, flags, labels=[0, 1]).ravel()
    both = np.unique(y).size == 2
    return {
        "rows": len(y),
        "churns": int(y.sum()),
        "prevalence": y.mean(),
        "roc_auc": roc_auc_score(y, p) if both else None,
        "average_precision": average_precision_score(y, p) if both else None,
        "accuracy": accuracy_score(y, flags),
        "balanced_accuracy": balanced_accuracy_score(y, flags) if both else None,
        "precision": precision_score(y, flags, zero_division=0),
        "recall": recall_score(y, flags, zero_division=0),
        "f1": f1_score(y, flags, zero_division=0),
        "specificity": tn / (tn + fp) if tn + fp else None,
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
        **calibration_metrics(y, p),
    }


def threshold_search(
    rows: pd.DataFrame, p: np.ndarray, capacity: float, cost: float, effect: float
) -> pd.DataFrame:
    """Rank validation-only probability floors under a hypothetical outreach policy."""
    y, price = rows.churn.to_numpy(), rows.monthly_price.to_numpy()
    thresholds = np.unique(
        np.r_[0, np.quantile(p, [0.75, 0.85, 0.9, 0.93, 0.95, 0.97, 0.99]), 1]
    )
    results = []
    for floor in thresholds:
        flags = prioritized(rows, p, floor, capacity)
        tp = int(y[flags].sum())
        value = float((y[flags] * price[flags]).sum() * effect - flags.sum() * cost)
        results.append(
            (
                floor,
                int(flags.sum()),
                tp,
                tp / flags.sum() if flags.any() else 0,
                tp / y.sum(),
                value,
            )
        )
    table = pd.DataFrame(
        results,
        columns=[
            "floor",
            "contacted",
            "churns_reached",
            "precision",
            "recall",
            "scenario_net",
        ],
    )
    return table.sort_values(
        ["scenario_net", "contacted"], ascending=[False, True]
    ).reset_index(drop=True)


def gains(rows: pd.DataFrame, p: np.ndarray) -> pd.DataFrame:
    """Measure top-capacity performance per cutoff and aggregate across cutoffs."""
    results = []
    y = rows.churn.to_numpy()
    for capacity in (0.01, 0.025, 0.05, 0.075, 0.10, 0.15, 0.20, 0.30, 0.50, 0.75, 1):
        selected = prioritized(rows, p, 0, capacity)
        reached, count = int(y[selected].sum()), int(selected.sum())
        precision = reached / count if count else None
        results.append(
            (
                capacity,
                count,
                reached,
                precision,
                reached / y.sum() if y.sum() else None,
                precision / y.mean() if count and y.mean() else None,
            )
        )
    return pd.DataFrame(
        results,
        columns=[
            "capacity",
            "selected",
            "churns_reached",
            "precision_at_k",
            "recall_at_k",
            "lift",
        ],
    )


def clustered_intervals(
    rows: pd.DataFrame, p: np.ndarray, repeats: int
) -> pd.DataFrame:
    """Resample customers as clusters while retaining all their test cutoff rows."""
    y = rows.churn.to_numpy()
    _, mapping = np.unique(rows.customer_id, return_inverse=True)
    n = mapping.max() + 1
    rng = np.random.default_rng(SEED)
    estimates = []
    for _ in range(repeats):
        weights = np.bincount(rng.integers(0, n, n), minlength=n)[mapping]
        if len(np.unique(y[weights > 0])) == 2:
            estimates.append(
                (
                    roc_auc_score(y, p, sample_weight=weights),
                    average_precision_score(y, p, sample_weight=weights),
                    np.average((y - p) ** 2, weights=weights),
                )
            )
    data = np.array(estimates, dtype=float).reshape(-1, 3)
    interval = (
        np.quantile(data, [0.025, 0.975], axis=0).T
        if len(data)
        else np.full((3, 2), np.nan)
    )
    return pd.DataFrame(interval, columns=["lower", "upper"]).assign(
        metric=["roc_auc", "average_precision", "brier"], valid_draws=len(data)
    )


def subgroup_metrics(
    rows: pd.DataFrame, p: np.ndarray, flagged: np.ndarray
) -> pd.DataFrame:
    """Evaluate demographic-free business groups with small-sample flags."""
    frame = rows.assign(
        score=p,
        flagged=flagged,
        rank_flag=prioritized(rows, p, 0, 0.10),
        tenure_group=pd.cut(
            rows.tenure_days, [0, 90, 180, 365, np.inf], include_lowest=True
        ),
    )
    results = []
    for column in ("plan", "region", "tenure_group", "cutoff", "experiment_variant"):
        for group, data in frame.groupby(column, observed=True):
            result = metrics(data.churn, data.score.to_numpy(), data.flagged.to_numpy())
            results.append(
                {
                    "dimension": column,
                    "group": str(group),
                    "limited_sample": min(
                        result["churns"], result["rows"] - result["churns"]
                    )
                    < 30,
                    "top10_contacted": int(data.rank_flag.sum()),
                    "top10_precision": precision_score(
                        data.churn, data.rank_flag, zero_division=0
                    ),
                    "top10_recall": recall_score(
                        data.churn, data.rank_flag, zero_division=0
                    ),
                    **result,
                }
            )
    return pd.DataFrame(results)


def score_population(
    model, rows: pd.DataFrame, floor: float, capacity: float
) -> pd.DataFrame:
    """Score currently eligible rows and separate exposure from policy selection."""
    from customer_intelligence.models.training import predictors

    if rows.churn.notna().any():
        raise ValueError("Current scoring expects unknown future labels.")
    p = model.probabilities(predictors(rows))
    result = rows.loc[
        :, ["customer_id", "cutoff", "plan", "region", "monthly_price"]
    ].copy()
    result["probability"] = p
    result["mrr_exposure"] = p * result.monthly_price
    result["prioritized"] = prioritized(rows, p, floor, capacity)
    return result


def scenarios(scores: pd.DataFrame) -> pd.DataFrame:
    """Sensitivity to capacity and assumptions about a separate retention intervention."""
    rows = []
    for cap in (0.05, 0.10, 0.20):
        mask = prioritized(scores, scores.probability.to_numpy(), 0, cap)
        n, exposure = int(mask.sum()), scores.loc[mask, "mrr_exposure"].sum()
        for cost in (0.5, 1, 2):
            for effect in (0.1, 0.2, 0.4):
                rows.append(
                    (
                        cap,
                        n,
                        exposure,
                        cost,
                        effect,
                        exposure * effect,
                        exposure * effect - n * cost,
                    )
                )
    return pd.DataFrame(
        rows,
        columns=[
            "capacity",
            "contacts",
            "selected_exposure",
            "cost_per_contact",
            "assumed_effectiveness",
            "potential_mrr_preserved",
            "one_month_net",
        ],
    )
