"""Fit comparable churn classifiers and choose models using only validation."""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

from customer_intelligence.features.dataset import CATEGORICAL, FEATURES, NUMERIC

SEED = 2026
EPS = 1e-7


def predictors(frame: pd.DataFrame) -> pd.DataFrame:
    """Allow only documented predictors and normalize nullable DuckDB columns."""
    if missing := set(FEATURES).difference(frame):
        raise ValueError(f"Missing scoring features: {sorted(missing)}")
    matrix = frame.loc[:, FEATURES].copy()
    matrix[list(NUMERIC)] = matrix[list(NUMERIC)].astype("float32")
    return matrix


def preprocess(scale: bool) -> ColumnTransformer:
    """Encode unknown categories safely and preserve empty numeric training columns."""
    numeric = Pipeline(
        [
            (
                "impute",
                SimpleImputer(
                    strategy="median", add_indicator=True, keep_empty_features=True
                ),
            ),
            ("scale", StandardScaler() if scale else "passthrough"),
        ]
    )
    categorical = Pipeline(
        [
            ("impute", SimpleImputer(strategy="constant", fill_value="unassigned")),
            (
                "encode",
                OneHotEncoder(
                    handle_unknown="ignore", sparse_output=False, dtype=np.float32
                ),
            ),
        ]
    )
    return ColumnTransformer(
        [("num", numeric, list(NUMERIC)), ("cat", categorical, list(CATEGORICAL))]
    )


def rule_bucket(x: pd.DataFrame) -> np.ndarray:
    """Count prespecified signals: failed prior billing and fewer than eight events/30 days."""
    return x.failures_1m.gt(0).to_numpy(dtype=int) + x.event_rate.lt(8).to_numpy(
        dtype=int
    )


@dataclass
class ChurnModel:
    """Serializable estimator plus optional calibration built on an independent time block."""

    name: str
    params: dict
    estimator: Pipeline | None = None
    baseline: np.ndarray | None = None
    calibrator: Any = None
    calibration: str = "raw"

    def raw(self, x: pd.DataFrame) -> np.ndarray:
        if self.estimator is not None:
            return np.clip(self.estimator.predict_proba(x)[:, 1], EPS, 1 - EPS)
        if self.name == "Business rule":
            return self.baseline[rule_bucket(x)]
        return np.full(len(x), self.baseline[0])

    def probabilities(self, x: pd.DataFrame) -> np.ndarray:
        probability = self.raw(x)
        if self.calibration == "sigmoid":
            probability = self.calibrator.predict_proba(logit(probability))[:, 1]
        elif self.calibration == "isotonic":
            probability = self.calibrator.predict(probability)
        return np.clip(probability, EPS, 1 - EPS)


def logit(p: np.ndarray) -> np.ndarray:
    return np.log(p / (1 - p)).reshape(-1, 1)


def fit_logistic(x: pd.DataFrame, y: pd.Series, strength: float = 1.0) -> Pipeline:
    """Fit training-only transformations followed by L2 logistic regression."""
    return Pipeline(
        [
            ("preprocess", preprocess(True)),
            ("model", LogisticRegression(C=strength, max_iter=500, random_state=SEED)),
        ]
    ).fit(x, y)


def fit_candidates(x: pd.DataFrame, y: pd.Series, quick: bool) -> list[ChurnModel]:
    """Fit bounded candidate grids and training-estimated baseline probabilities."""
    prevalence = (float(y.sum()) + 1) / (len(y) + 2)
    buckets = rule_bucket(x)
    rates = np.array(
        [
            (float(y.iloc[buckets == i].sum()) + 10 * prevalence)
            / ((buckets == i).sum() + 10)
            for i in range(3)
        ]
    )
    models = [
        ChurnModel("Prevalence", {"laplace": 1}, baseline=np.array([prevalence])),
        ChurnModel(
            "Business rule",
            {"events_per_30_days": 8, "prior_strength": 10},
            baseline=rates,
        ),
    ]
    for c in (0.5,) if quick else (0.15, 1.0):
        models.append(
            ChurnModel("Logistic Regression", {"C": c}, fit_logistic(x, y, c))
        )
    for depth in (5,) if quick else (5, 9):
        params = dict(
            max_depth=depth,
            n_estimators=24 if quick else 65,
            min_samples_leaf=70 if not quick else 8,
            max_samples=0.7,
            n_jobs=2,
            random_state=SEED,
        )
        fitted = Pipeline(
            [
                ("preprocess", preprocess(False)),
                ("model", RandomForestClassifier(**params)),
            ]
        ).fit(x, y)
        models.append(ChurnModel("Random Forest", params, fitted))
    for depth in (3,) if quick else (2, 4):
        params = dict(
            max_depth=depth,
            n_estimators=35 if quick else 110,
            learning_rate=0.07,
            subsample=0.8,
            colsample_bytree=0.8,
            min_child_weight=15,
            tree_method="hist",
            n_jobs=2,
            random_state=SEED,
        )
        fitted = Pipeline(
            [("preprocess", preprocess(False)), ("model", XGBClassifier(**params))]
        ).fit(x, y)
        models.append(ChurnModel("XGBoost", params, fitted))
    return models


def reliability(
    y: pd.Series | np.ndarray, p: np.ndarray, bins: int = 10
) -> pd.DataFrame:
    """Audit equal-width score bins, including counts for reproducible ECE."""
    frame = pd.DataFrame(
        {
            "y": np.asarray(y),
            "p": p,
            "bin": np.minimum((p * bins).astype(int), bins - 1),
        }
    )
    return frame.groupby("bin", as_index=False).agg(
        n=("y", "size"), mean_score=("p", "mean"), observed=("y", "mean")
    )


def calibration_metrics(y: pd.Series | np.ndarray, p: np.ndarray) -> dict:
    bins = reliability(y, p)
    return {
        "brier": brier_score_loss(y, p),
        "log_loss": log_loss(y, np.column_stack([1 - p, p]), labels=[0, 1]),
        "calibration_bias": float(np.mean(p) - np.mean(y)),
        "ece": float(np.average(abs(bins.mean_score - bins.observed), weights=bins.n)),
    }


def calibrate(
    model: ChurnModel,
    x_cal: pd.DataFrame,
    y_cal: pd.Series,
    x_val: pd.DataFrame,
    y_val: pd.Series,
) -> list[dict]:
    """Fit calibrators on a separate block and retain only validation-supported changes."""
    raw_cal = model.raw(x_cal)
    baseline = calibration_metrics(y_val, model.raw(x_val))
    rows = [{"model": model.name, "method": "raw", **baseline}]
    if np.unique(raw_cal).size < 2:
        return rows
    methods = {
        "sigmoid": LogisticRegression(C=1000, random_state=SEED).fit(
            logit(raw_cal), y_cal
        ),
        "isotonic": IsotonicRegression(out_of_bounds="clip").fit(raw_cal, y_cal),
    }
    best, choice = baseline["brier"] - 1e-5, "raw"
    for name, fitted in methods.items():
        model.calibration, model.calibrator = name, fitted
        scores = calibration_metrics(y_val, model.probabilities(x_val))
        rows.append({"model": model.name, "method": name, **scores})
        if scores["brier"] <= best and scores["log_loss"] <= baseline["log_loss"]:
            best, choice = scores["brier"], name
    model.calibration, model.calibrator = choice, methods.get(choice)
    return rows


def select_models(parts: dict[str, pd.DataFrame], quick: bool) -> tuple:
    """Select hyperparameters and the overall model by raw validation AP before test."""
    train, cal, val = (parts[name] for name in ("train", "calibration", "validation"))
    x_train, x_cal, x_val = (predictors(part) for part in (train, cal, val))
    leaders, candidates = {}, []
    for model in fit_candidates(x_train, train.churn, quick):
        p = model.raw(x_val)
        ap = average_precision_score(val.churn, p)
        brier = brier_score_loss(val.churn, p)
        ranking = (ap, -brier)
        candidates.append(
            {
                "model": model.name,
                "parameters": str(model.params),
                "validation_ap": ap,
                "validation_brier": brier,
            }
        )
        if model.name not in leaders or ranking > leaders[model.name][0]:
            leaders[model.name] = (ranking, model)
    selected = max(leaders.values(), key=lambda pair: pair[0])[1]
    models = {name: model for name, (_, model) in leaders.items()}
    comparisons = []
    for model in models.values():
        rows = calibrate(model, x_cal, cal.churn, x_val, val.churn)
        comparisons.extend(
            {**row, "retained": row["method"] == model.calibration} for row in rows
        )
    return selected, models, pd.DataFrame(candidates), pd.DataFrame(comparisons)
