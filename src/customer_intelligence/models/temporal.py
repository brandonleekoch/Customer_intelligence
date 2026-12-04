"""Chronological partitions and coverage diagnostics for model selection."""

import pandas as pd

from customer_intelligence.features.dataset import FEATURES


def split_temporal(frame: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Return training, calibration, validation and test blocks without overlapping labels."""
    if frame.churn.isna().any():
        raise ValueError("Training data contains administratively unobserved labels.")
    dates = sorted(frame.cutoff.unique())
    if len(dates) < 4:
        raise ValueError(
            "At least four completed prediction cutoffs are needed for temporal evaluation."
        )
    declared = pd.to_datetime(["2025-01-01", "2025-04-01", "2025-08-01"])
    if dates[0] == pd.Timestamp("2024-02-01") and dates[-1] == pd.Timestamp(
        "2025-12-01"
    ):
        cal, val, test = declared
    else:
        test_count = max(1, len(dates) // 5)
        cal, val, test = (
            dates[-test_count - 2],
            dates[-test_count - 1],
            dates[-test_count],
        )
    parts = {
        "train": frame.loc[frame.cutoff.lt(cal)],
        "calibration": frame.loc[frame.cutoff.ge(cal) & frame.cutoff.lt(val)],
        "validation": frame.loc[frame.cutoff.ge(val) & frame.cutoff.lt(test)],
        "test": frame.loc[frame.cutoff.ge(test)],
    }
    for (name, left), right in zip(
        list(parts.items())[:-1], list(parts.values())[1:], strict=True
    ):
        if left.empty or right.empty or left.horizon_end.max() > right.cutoff.min():
            raise ValueError(
                f"Missing block or unavailable labels before the split after {name}."
            )
        if left.churn.nunique() != 2:
            raise ValueError(
                f"{name} needs both churn classes for temporal model fitting or selection."
            )
    return parts


def diagnostics(parts: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Summarize temporal ranges, prevalence, overlaps and missingness."""
    rows, prevalence, missing, drift, overlap = [], [], [], [], []
    train = parts["train"]
    for name, frame in parts.items():
        rows.append(
            (
                name,
                len(frame),
                frame.customer_id.nunique(),
                frame.cutoff.min(),
                frame.cutoff.max(),
                frame.horizon_end.max(),
                int(frame.churn.sum()),
                frame.churn.mean(),
            )
        )
        prevalence.append(
            frame.groupby("cutoff")
            .churn.agg(["size", "mean"])
            .reset_index()
            .assign(split=name)
        )
        missing.extend(
            (name, column, value)
            for column, value in frame.loc[:, FEATURES].isna().mean().items()
        )
        for column in (
            "event_rate",
            "tenure_days",
            "failure_rate_history",
            "tickets_3m",
            "events_3m",
        ):
            old, new = train[column], frame[column]
            scale = old.std()
            drift.append(
                (
                    name,
                    column,
                    old.mean(),
                    new.mean(),
                    (new.mean() - old.mean()) / scale if scale else None,
                )
            )
        for other_name, other in parts.items():
            overlap.append(
                (name, other_name, len(set(frame.customer_id) & set(other.customer_id)))
            )
    return {
        "splits": pd.DataFrame(
            rows,
            columns=[
                "split",
                "rows",
                "customers",
                "start",
                "end",
                "latest_label",
                "churns",
                "prevalence",
            ],
        ),
        "monthly_prevalence": pd.concat(prevalence, ignore_index=True),
        "missingness": pd.DataFrame(
            missing, columns=["split", "feature", "missing_rate"]
        ),
        "drift": pd.DataFrame(
            drift, columns=["split", "feature", "train_mean", "mean", "train_sd_shift"]
        ),
        "overlap": pd.DataFrame(
            overlap, columns=["split", "other_split", "shared_customers"]
        ),
    }
