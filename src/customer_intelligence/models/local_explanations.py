"""Export safe raw-logit contributions from the trusted local logistic scorer."""

import numpy as np
import pandas as pd

from customer_intelligence.models.training import ChurnModel, predictors


def logistic_contributions(
    model: ChurnModel, current: pd.DataFrame, scores: pd.DataFrame
) -> pd.DataFrame:
    """Summarize per-customer encoded contributions without serializing executable objects."""
    if model.name != "Logistic Regression" or model.estimator is None:
        raise ValueError(
            "Local log-odds contributions require the selected logistic estimator."
        )
    if (
        not current[["customer_id", "cutoff"]]
        .reset_index(drop=True)
        .equals(scores[["customer_id", "cutoff"]].reset_index(drop=True))
    ):
        raise ValueError("Scores and source features are not aligned.")
    x = predictors(current)
    pre = model.estimator.named_steps["preprocess"]
    final = model.estimator.named_steps["model"]
    terms = np.asarray(pre.transform(x)) * final.coef_[0]
    raw = model.raw(x)
    largest = np.argsort(-np.abs(terms), axis=1, kind="stable")[:, :5]
    values = np.take_along_axis(terms, largest, axis=1)
    labels = pre.get_feature_names_out()[largest]
    values = np.column_stack((values, terms.sum(axis=1) - values.sum(axis=1)))
    labels = np.column_stack((labels, np.repeat("Other encoded features", len(labels))))
    count = values.shape[1]
    return pd.DataFrame(
        {
            "customer_id": np.repeat(current.customer_id.to_numpy(), count),
            "cutoff": np.repeat(current.cutoff.to_numpy(), count),
            "model": model.name,
            "feature": labels.ravel(),
            "log_odds_contribution": values.ravel(),
            "intercept": float(final.intercept_[0]),
            "raw_probability": np.repeat(raw, count),
            "calibrated_probability": np.repeat(scores.probability.to_numpy(), count),
        }
    )
