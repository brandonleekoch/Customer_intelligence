"""Build features, train churn models, score accounts and segment current behavior."""

import argparse
import json
import logging
from importlib.metadata import distributions, version
from pathlib import Path

import duckdb
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import precision_recall_curve, roc_curve

from customer_intelligence.features.dataset import (
    FEATURES,
    build_features,
    read_features,
)
from customer_intelligence.models.evaluation import (
    clustered_intervals,
    gains,
    metrics,
    prioritized,
    scenarios,
    score_population,
    subgroup_metrics,
    threshold_search,
)
from customer_intelligence.models.segmentation import profile_scores, segment
from customer_intelligence.models.temporal import diagnostics, split_temporal
from customer_intelligence.models.training import (
    SEED,
    fit_logistic,
    predictors,
    reliability,
    select_models,
)

LOGGER = logging.getLogger(__name__)
CAPACITY = 0.10
COST = 1.0
EFFECT = 0.20


def write_tables(output: Path, tables: dict[str, pd.DataFrame]) -> None:
    """Write ordered reporting tables under a fixed artifact namespace."""
    folder = output / "tables"
    folder.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_csv(folder / f"{name}.csv", index=False)


def write_parquet(frame: pd.DataFrame, path: Path) -> None:
    """Export a typed local customer-level artifact."""
    with duckdb.connect() as con:
        con.register("export_table", frame)
        con.execute(
            "COPY export_table TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(path)]
        )


def write_json(path: Path, data: dict) -> None:
    """Persist reproducibility and scoring metadata."""
    path.write_text(json.dumps(data, indent=2, default=str, allow_nan=False) + "\n")


def holdout_sensitivity(parts: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Fit a separate logistic baseline without customers assigned to a stable ID holdout."""
    train, test = parts["train"], parts["test"]

    def holdout(frame: pd.DataFrame) -> pd.Series:
        return pd.util.hash_pandas_object(frame.customer_id, index=False).mod(5).eq(0)

    fit, unseen = train.loc[~holdout(train)], test.loc[holdout(test)]
    if unseen.empty or fit.churn.nunique() < 2:
        return pd.DataFrame([{"status": "Insufficient customer-disjoint sample"}])
    model = fit_logistic(predictors(fit), fit.churn)
    p = model.predict_proba(predictors(unseen))[:, 1]
    flags = prioritized(unseen, p, 0, CAPACITY)
    return pd.DataFrame(
        [
            {
                "status": "Logistic customer-disjoint sensitivity",
                "train_customers": fit.customer_id.nunique(),
                "test_customers": unseen.customer_id.nunique(),
                "shared_customers": 0,
                **metrics(unseen.churn, p, flags),
            }
        ]
    )


def evaluate(
    parts, models, selected, floor: float, quick: bool
) -> dict[str, pd.DataFrame]:
    """Evaluate locked choices and baseline comparisons across chronological data."""
    validation, test = parts["validation"], parts["test"]
    tables = diagnostics(parts)
    rows, operating_rows, pr, roc, bins, calibration = [], [], [], [], [], []
    for split, frame in (("validation", validation), ("test", test)):
        x = predictors(frame)
        for name, model in models.items():
            p = model.probabilities(x)
            flags = prioritized(frame, p, 0, CAPACITY)
            rows.append(
                {
                    "split": split,
                    "model": name,
                    "calibration": model.calibration,
                    **metrics(frame.churn, p, flags),
                }
            )
            if split != "test":
                continue
            if frame.churn.nunique() == 2:
                precision, recall, _ = precision_recall_curve(frame.churn, p)
                fpr, tpr, _ = roc_curve(frame.churn, p)
                pr.append(
                    pd.DataFrame(
                        {"model": name, "precision": precision, "recall": recall}
                    )
                )
                roc.append(pd.DataFrame({"model": name, "fpr": fpr, "tpr": tpr}))
            for method, scores in (("raw", model.raw(x)), ("retained", p)):
                bins.append(
                    reliability(frame.churn, scores).assign(model=name, method=method)
                )
                result = metrics(frame.churn, scores, flags)
                calibration.append(
                    {
                        "model": name,
                        "method": method,
                        **{
                            k: result[k]
                            for k in ("brier", "log_loss", "calibration_bias", "ece")
                        },
                    }
                )
    p = selected.probabilities(predictors(test))
    flags = prioritized(test, p, floor, CAPACITY)
    operating_rows.append(
        {
            "model": selected.name,
            "floor": floor,
            "capacity": CAPACITY,
            **metrics(test.churn, p, flags),
        }
    )
    tables.update(
        {
            "model_metrics": pd.DataFrame(rows),
            "test_operating_metrics": pd.DataFrame(operating_rows),
            "test_pr": pd.concat(pr, ignore_index=True)
            if pr
            else pd.DataFrame(columns=["model", "precision", "recall"]),
            "test_roc": pd.concat(roc, ignore_index=True)
            if roc
            else pd.DataFrame(columns=["model", "fpr", "tpr"]),
            "test_reliability": pd.concat(bins, ignore_index=True),
            "test_calibration": pd.DataFrame(calibration),
            "test_top_k": gains(test, p),
            "test_intervals": clustered_intervals(test, p, 30 if quick else 150),
            "subgroups": subgroup_metrics(test, p, flags),
            "customer_disjoint": holdout_sensitivity(parts),
        }
    )
    return tables


def train(features: Path, output: Path, quick: bool) -> None:
    """Fit and evaluate locked models, then store the trusted-local artifact."""
    frame = read_features(features / "labeled.parquet")
    parts = split_temporal(frame)
    selected, models, candidates, calibration = select_models(parts, quick)
    valid = parts["validation"]
    thresholds = threshold_search(
        valid, selected.probabilities(predictors(valid)), CAPACITY, COST, EFFECT
    )
    floor = float(thresholds.iloc[0].floor)
    tables = evaluate(parts, models, selected, floor, quick)
    tables.update(
        {
            "candidates": candidates,
            "validation_calibration": calibration,
            "validation_thresholds": thresholds,
        }
    )
    from customer_intelligence.models.explain import explain

    explanations, explanation_meta = explain(selected, models, valid)
    tables.update(explanations)
    write_tables(output, tables)
    versions = {
        name: version(name)
        for name in ("duckdb", "numpy", "pandas", "scikit-learn", "shap", "joblib")
    }
    versions["xgboost"] = (
        version("xgboost-cpu")
        if "xgboost-cpu" in {d.metadata["Name"] for d in distributions()}
        else version("xgboost")
    )
    metadata = {
        "selected_model": selected.name,
        "parameters": selected.params,
        "candidate_parameters": {name: model.params for name, model in models.items()},
        "calibration": selected.calibration,
        "floor": floor,
        "capacity": CAPACITY,
        "outreach_cost": COST,
        "assumed_effectiveness": EFFECT,
        "features": list(FEATURES),
        "seed": SEED,
        "training_start": str(parts["train"].cutoff.min().date()),
        "training_end": str(parts["train"].cutoff.max().date()),
        "snapshot_test_end": str(parts["test"].cutoff.max().date()),
        "versions": versions,
        "explanation": explanation_meta,
    }
    write_json(output / "model_metadata.json", metadata)
    joblib.dump(selected, output / "selected_model.joblib")
    LOGGER.info(
        "Selected %s with %s calibration; saved fitted preprocessing and metadata.",
        selected.name,
        selected.calibration,
    )


def score(features: Path, output: Path) -> None:
    """Score current customers using the model produced in this trusted output directory."""
    current = read_features(features / "current.parquet")
    metadata = json.loads((output / "model_metadata.json").read_text())
    if metadata["features"] != list(FEATURES) or current.empty:
        raise ValueError(
            "Current scoring requires a nonempty snapshot and matching feature schema."
        )
    if current.cutoff.min() <= pd.Timestamp(metadata["snapshot_test_end"]):
        raise ValueError(
            "Current inference cutoff must follow the model's evaluation snapshot."
        )
    fitted = joblib.load(output / "selected_model.joblib")
    scores = score_population(fitted, current, metadata["floor"], metadata["capacity"])
    write_parquet(scores, output / "risk_scores.parquet")
    if fitted.name == "Logistic Regression":
        from customer_intelligence.models.local_explanations import (
            logistic_contributions,
        )

        write_parquet(
            logistic_contributions(fitted, current, scores),
            output / "local_contributions.parquet",
        )
    risk = scores.probability
    summary = {
        "cutoff": str(current.cutoff.max().date()),
        "customers": len(scores),
        "total_mrr": float(scores.monthly_price.sum()),
        "mean_risk": float(risk.mean()),
        "expected_churns": float(risk.sum()),
        "expected_mrr_exposure": float(scores.mrr_exposure.sum()),
        "prioritized": int(scores.prioritized.sum()),
        "prioritized_exposure": float(
            scores.loc[scores.prioritized, "mrr_exposure"].sum()
        ),
    }
    write_json(output / "current_summary.json", summary)
    write_tables(
        output,
        {
            "outreach_scenarios": scenarios(scores),
            "current_risk_hist": risk_hist(scores),
        },
    )
    LOGGER.info("Scored %s current eligible customers.", len(scores))


def risk_hist(scores: pd.DataFrame) -> pd.DataFrame:
    """Build compact portfolio risk histogram bins."""
    frequencies, edges = np.histogram(
        scores.probability, bins=24, range=(0, max(scores.probability.max(), 0.10))
    )
    return pd.DataFrame(
        {"left": edges[:-1], "right": edges[1:], "customers": frequencies}
    )


def cluster(features: Path, output: Path) -> None:
    """Fit behavior-only segmentation, then profile scores when they are available."""
    current = read_features(features / "current.parquet")
    assignments, tables, fitted = segment(current)
    write_parquet(assignments, output / "segments.parquet")
    if (output / "risk_scores.parquet").exists():
        with duckdb.connect() as con:
            scores = con.read_parquet(str(output / "risk_scores.parquet")).df()
        scores["cutoff"] = pd.to_datetime(scores.cutoff)
        combined, profile, mix = profile_scores(
            assignments, scores, tables["cluster_behavior"]
        )
        if len(combined) != len(assignments):
            raise ValueError("Risk scores and segmentation snapshot do not align.")
        write_parquet(combined, output / "segmented_scores.parquet")
        tables.update({"segment_profiles": profile, "segment_plan_mix": mix})
    write_tables(output, tables)
    write_json(
        output / "segment_metadata.json",
        {
            "features": list(fitted["features"]),
            "pca_variance": fitted["pca_variance"],
            "clusters": int(assignments.segment.nunique()),
        },
    )
    LOGGER.info("Segmented %s current customers.", len(assignments))


def main() -> None:
    """Run individual stages or reproduce the full portfolio workflow."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("features", "train", "score", "segment", "report", "run")
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=Path("data/processed/customer_intelligence.duckdb"),
    )
    parser.add_argument(
        "--config", type=Path, help="Matching generation TOML, inferred by default"
    )
    parser.add_argument("--output", type=Path, default=Path("reports/generated-ml"))
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Smaller trees and fewer bootstrap replicates",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    output = args.output
    features = output / "features"
    try:
        if args.command in ("features", "run"):
            build_features(args.database, features, args.config)
        if args.command in ("train", "run"):
            train(features, output, args.quick)
        if args.command in ("score", "run"):
            score(features, output)
        if args.command in ("segment", "run"):
            cluster(features, output)
        if args.command in ("report", "run"):
            from customer_intelligence.models.figures import render

            render(output)
    except (ValueError, OSError, duckdb.Error) as exc:
        parser.exit(1, f"Modeling workflow unavailable: {exc}\n")
