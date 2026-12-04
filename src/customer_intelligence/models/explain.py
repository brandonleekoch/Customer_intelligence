"""Validation permutation, logistic coefficients and tree SHAP audit artifacts."""

import numpy as np
import pandas as pd
import shap
from scipy.special import expit
from sklearn.metrics import average_precision_score

from customer_intelligence.models.training import SEED, ChurnModel, predictors


def explain(
    selected: ChurnModel, models: dict[str, ChurnModel], validation: pd.DataFrame
) -> tuple:
    """Explain locked models on reproducible validation samples."""
    rng = np.random.default_rng(SEED)
    positions = rng.choice(len(validation), min(3500, len(validation)), replace=False)
    sample = validation.iloc[positions]
    x = predictors(sample)
    y = sample.churn
    baseline = average_precision_score(y, selected.probabilities(x))
    importance = []
    groups = [
        (name, [name]) for name in x.columns if name not in ("plan", "monthly_price")
    ]
    groups.append(("plan + monthly_price", ["plan", "monthly_price"]))
    for label, columns in groups:
        changes = []
        for _ in range(3):
            shifted = x.copy()
            order = rng.permutation(len(x))
            for column in columns:
                shifted[column] = x[column].to_numpy()[order]
            changes.append(
                baseline - average_precision_score(y, selected.probabilities(shifted))
            )
        importance.append((label, np.mean(changes), np.std(changes)))
    permutation = pd.DataFrame(
        importance, columns=["feature", "mean_ap_decrease", "repeat_sd"]
    ).sort_values("mean_ap_decrease", ascending=False)

    logistic = models["Logistic Regression"].estimator
    coefficients = logistic.named_steps["model"].coef_[0]
    coef = pd.DataFrame(
        {
            "encoded_feature": logistic.named_steps[
                "preprocess"
            ].get_feature_names_out(),
            "coefficient": coefficients,
            "odds_ratio": np.exp(coefficients),
        }
    )
    coef = coef.iloc[np.argsort(-np.abs(coefficients))]
    # XGBoost path-dependent SHAP uses the raw log-odds scale. If the selected
    # model is a different family, these values belong to the XGBoost benchmark.
    tree_model = models["XGBoost"]
    pipeline = tree_model.estimator
    transform = pipeline.named_steps["preprocess"]
    matrix = transform.transform(x.iloc[: min(400, len(x))])
    names = transform.get_feature_names_out()
    explanation = shap.TreeExplainer(pipeline.named_steps["model"])(matrix)
    magnitude = np.abs(explanation.values).mean(axis=0)
    ranked = np.argsort(-magnitude)
    summary = pd.DataFrame(
        {"feature": names[ranked], "mean_abs_log_odds": magnitude[ranked]}
    )
    beeswarm = pd.DataFrame(
        [
            (name, row, value, matrix[row, idx])
            for idx in ranked[:10]
            for name in [names[idx]]
            for row, value in enumerate(explanation.values[:, idx])
        ],
        columns=["feature", "sample_row", "shap_value", "encoded_value"],
    )
    dependence_feature = next(idx for idx in ranked if names[idx].startswith("num__"))
    dependence = pd.DataFrame(
        {
            "feature": names[dependence_feature],
            "encoded_value": matrix[:, dependence_feature],
            "shap_value": explanation.values[:, dependence_feature],
        }
    )
    local_idx = int(np.argmax(explanation.values.sum(axis=1)))
    local = pd.DataFrame(
        {
            "feature": names,
            "encoded_value": matrix[local_idx],
            "shap_value": explanation.values[local_idx],
        }
    ).sort_values("shap_value", key=abs, ascending=False)
    base = float(explanation.base_values[local_idx])
    reconstructed = float(expit(base + local.shap_value.sum()))
    raw = float(tree_model.raw(x.iloc[[local_idx]])[0])
    if not np.isclose(reconstructed, raw, atol=1e-5):
        raise ValueError(
            "SHAP contributions do not reconcile to the raw benchmark probability."
        )
    return {
        "permutation": permutation,
        "logistic_coefficients": coef,
        "shap_global": summary,
        "shap_beeswarm": beeswarm,
        "shap_dependence": dependence,
        "shap_local": local,
    }, {
        "model": "XGBoost",
        "permutation_model": selected.name,
        "permutation_rows": len(sample),
        "shap_rows": len(matrix),
        "local_sample_row": local_idx,
        "local_base_log_odds": base,
        "local_raw_probability": raw,
        "local_calibrated_probability": float(
            tree_model.probabilities(x.iloc[[local_idx]])[0]
        ),
    }
