"""Dashboard data contract and bounded read-only access to milestone outputs."""

import json
import os
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import streamlit as st

from customer_intelligence.analytics.queries import connect
from customer_intelligence.forecasting.history import financial_history

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "dashboard/assets/demo"
DATASET_COMMAND = "uv run --no-sync customer-intelligence run"
STAGE_COMMANDS = {
    "experiment": "uv run --no-sync customer-intelligence-experiment",
    "model": "uv run --no-sync customer-intelligence-ml run",
    "forecast": "uv run --no-sync customer-intelligence-forecast",
}
STAGE_DIRS = {
    "experiment": "generated-experiment",
    "model": "generated-ml/tables",
    "forecast": "generated-forecast",
}
SCHEMAS = {
    "experiment": {
        "population": "horizon control treatment treatment_share p_value flag",
        "balance": "covariate level smd control treatment",
        "effects": "outcome n_control n_treatment control treatment effect relative lower upper p_value holm_p_value family",
        "guardrails": "outcome effect lower upper safety_margin bound_used",
        "subgroups": "covariate level n_control n_treatment effect lower upper",
        "interactions": "covariate p_value",
        "survival_curve": "variant days at_risk survival lower upper",
        "survival_at_days": "variant days at_risk survival",
        "business_impact": "metric rollout_customers estimate lower upper",
    },
    "model": {
        "model_metrics": "split model rows prevalence roc_auc average_precision precision recall brier log_loss calibration",
        "splits": "split rows customers start end prevalence",
        "test_operating_metrics": "model floor capacity precision recall tn fp fn tp",
        "test_reliability": "model method mean_score observed n",
        "test_top_k": "capacity recall_at_k precision_at_k lift",
        "permutation": "feature mean_ap_decrease repeat_sd",
        "logistic_coefficients": "encoded_feature coefficient odds_ratio",
        "shap_global": "feature mean_abs_log_odds",
        "shap_beeswarm": "feature sample_row shap_value encoded_value",
        "segment_profiles": "segment customers mean_risk total_mrr expected_mrr_exposure event_rate tenure_days failure_rate_history ticket_rate",
        "cluster_pca": "segment pc1 pc2",
        "outreach_scenarios": "capacity contacts selected_exposure cost_per_contact assumed_effectiveness potential_mrr_preserved one_month_net",
        "current_risk_hist": "left right customers",
        "test_intervals": "metric lower upper valid_draws",
    },
    "forecast": {
        "historical_monthly": "month closing_subscribers ending_mrr cash_collections acquisitions cancellations",
        "forecast_metrics": "target block horizon model selected origins mae rmse wape bias coverage_95 interval_origins_95 width_95",
        "model_selection": "target model validation_origins expected_origins qualified validation_mae",
        "backtest_predictions": "target block horizon model issuance target_month actual prediction status",
        "forward_forecasts": "target model issuance target_month horizon prediction status interval_errors lower_80 upper_80 lower_95 upper_95",
        "scenario_assumptions": "scenario acquisitions churn failure mix",
        "scenario_projections": "scenario month horizon closing_subscribers ending_mrr cash_collections cumulative_cash",
        "simulation_summary": "scenario metric horizon p025 p10 median p90 p975 hypothetical_target probability_below_target",
        "sensitivity": "factor requested_change ending_mrr_change cumulative_cash_change",
    },
}
META = {
    "experiment": {"summary": {"populations", "survival", "decision"}},
    "model": {
        "model_metadata": {
            "selected_model",
            "calibration",
            "snapshot_test_end",
            "explanation",
        },
        "current_summary": {
            "cutoff",
            "customers",
            "total_mrr",
            "expected_mrr_exposure",
            "mean_risk",
            "prioritized",
        },
        "segment_metadata": {"features", "clusters"},
    },
    "forecast": {
        "model_metadata": {
            "issuance",
            "months",
            "selected_models",
            "history_end",
            "history_start",
        }
    },
}
HISTORY_SCHEMAS = {
    "monthly": "month plan region acquisitions cancellations mau active_subscribers cumulative_acquired ending_mrr arr cash_collections churn_rate retention_rate opening_subscribers opening_cancellations exposed_subscribers subscriber_days events tickets beginning_mrr new_mrr churned_mrr arpu payment_attempts failed_attempts failed_amount",
    "customers": "month plan region tenure acquisitions cancellations opening_subscribers active_subscribers opening_cancellations exposed_subscribers mau subscriber_days events tickets",
    "cohorts": "cohort_month plan region month lifecycle_month cohort_size retained",
    "history": "month closing_subscribers ending_mrr cash_collections acquisitions cancellations",
    "plans": "month plan price closing_subscribers acquisitions opening_subscribers opening_cancellations payment_attempts failed_payments",
    "assignments": "variant assigned day_30 day_60 day_90",
}
TEXT_FIELDS = {
    "month",
    "cohort_month",
    "plan",
    "region",
    "tenure",
    "variant",
    "horizon",
    "covariate",
    "level",
    "outcome",
    "family",
    "basis",
    "bound_used",
    "metric",
    "model",
    "method",
    "calibration",
    "split",
    "start",
    "end",
    "feature",
    "encoded_feature",
    "target",
    "block",
    "issuance",
    "target_month",
    "status",
    "scenario",
    "mix",
    "churn",
    "failure",
    "factor",
    "flag",
    "qualified",
    "selected",
}
TENURE_BANDS = ("0–2 months", "3–5 months", "6–11 months", "12+ months")
TENURE_SQL = """
SELECT month, plan, region,
       CASE WHEN lifecycle_month < 3 THEN '0–2 months' WHEN lifecycle_month < 6 THEN '3–5 months'
            WHEN lifecycle_month < 12 THEN '6–11 months' ELSE '12+ months' END AS tenure,
       count(*) FILTER (WHERE acquired) AS acquisitions, count(*) FILTER (WHERE canceled) AS cancellations,
       count(*) FILTER (WHERE opening) AS opening_subscribers, count(*) FILTER (WHERE closing) AS active_subscribers,
       count(*) FILTER (WHERE opening AND canceled) AS opening_cancellations,
       count(*) AS exposed_subscribers, count(*) FILTER (WHERE events > 0) AS mau,
       sum(exposure_days) AS subscriber_days, sum(events) AS events, sum(tickets) AS tickets
FROM customer_month GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, 3, 4
"""


class DataIssue(ValueError):
    """Safe, user-facing setup or compatibility problem."""


@dataclass(frozen=True)
class Source:
    """Location of a resolved full snapshot or immutable aggregate bundle."""

    mode: str
    data: Path
    reports: Path
    demo: Path = DEMO

    @property
    def database(self) -> Path:
        return self.data / "processed/customer_intelligence.duckdb"

    @property
    def config(self) -> Path:
        return self.data / "raw/generation.toml"

    @property
    def is_demo(self) -> bool:
        return self.mode == "demo"


def preferred_source() -> Source:
    """Choose an explicit demo/full default and support separate local snapshot roots."""
    data = Path(os.environ.get("CI_DASHBOARD_DATA", ROOT / "data")).resolve()
    reports = Path(os.environ.get("CI_DASHBOARD_REPORTS", ROOT / "reports")).resolve()
    source = Source("full", data, reports)
    flag = os.environ.get("CI_DASHBOARD_MODE", "").lower()
    if flag == "demo" or (
        flag != "full" and not (source.database.is_file() and source.config.is_file())
    ):
        return Source("demo", data, reports)
    return source


def version_of(path: Path) -> tuple:
    """Snapshot identity for Streamlit caches, including atomic file replacements."""
    try:
        stat = path.stat()
    except FileNotFoundError:
        return ()
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)


def verify_columns(frame: pd.DataFrame, fields: str, label: str) -> pd.DataFrame:
    """Reject incompatible artifacts before charts use them."""
    if missing := set(fields.split()).difference(frame):
        raise DataIssue(
            f"{label} has an incompatible schema. Missing fields: {', '.join(sorted(missing))}."
        )
    return frame


@st.cache_data(show_spinner=False, max_entries=90)
def cached_csv(path: Path, version: tuple) -> pd.DataFrame:
    return pd.read_csv(path, keep_default_na=False, na_values=[""])


@st.cache_data(show_spinner=False, max_entries=30)
def cached_json(path: Path, version: tuple) -> dict:
    return json.loads(path.read_text())


def read_csv(path: Path, fields: str, label: str) -> pd.DataFrame:
    token = version_of(path)
    if not token:
        raise DataIssue(f"{label} is missing.")
    try:
        frame = cached_csv(path, token)
    except (OSError, ValueError, UnicodeError):
        raise DataIssue(
            f"{label} could not be read. Regenerate the matching artifacts."
        ) from None
    verify_columns(frame, fields, label)
    if frame.empty:
        raise DataIssue(f"{label} has no rows for this snapshot.")
    try:
        numeric = set(fields.split()).difference(TEXT_FIELDS)
        if "horizon" in frame and label.startswith("forecast"):
            numeric.add("horizon")
        for name in numeric:
            frame[name] = pd.to_numeric(frame[name], errors="raise")
    except (ValueError, TypeError):
        raise DataIssue(f"{label} contains invalid numeric fields.") from None
    return frame


def read_json(path: Path, fields: set[str], label: str) -> dict:
    token = version_of(path)
    if not token:
        raise DataIssue(f"{label} is missing.")
    try:
        data = cached_json(path, token)
    except (OSError, ValueError, UnicodeError):
        raise DataIssue(
            f"{label} could not be read. Regenerate the matching artifacts."
        ) from None
    if not isinstance(data, dict) or not fields.issubset(data):
        raise DataIssue(f"{label} has an incompatible schema.")
    return data


def build_history(database: Path, config: Path) -> dict[str, pd.DataFrame]:
    """Aggregate once in DuckDB. Browser sessions never receive unaggregated events."""
    with connect(database, config) as con:
        history, plans = financial_history(con)
        return {
            "monthly": con.sql(
                "SELECT * FROM monthly_segments ORDER BY month, plan, region"
            ).df(),
            "customers": con.sql(TENURE_SQL).df(),
            "cohorts": con.sql(
                "SELECT * FROM cohort_retention ORDER BY cohort_month, plan, region, month"
            ).df(),
            "history": history,
            "plans": plans,
            "assignments": con.sql("""
                SELECT variant, count(*) AS assigned,
                       count(*) FILTER (WHERE assigned_at + INTERVAL '30 days' <= window_end) AS day_30,
                       count(*) FILTER (WHERE assigned_at + INTERVAL '60 days' <= window_end) AS day_60,
                       count(*) FILTER (WHERE assigned_at + INTERVAL '90 days' <= window_end) AS day_90
                FROM main.experiment_assignments CROSS JOIN analysis_window
                WHERE experiment_id = 'onboarding_v1' GROUP BY variant ORDER BY variant
            """).df(),
        }


@st.cache_data(show_spinner=False, max_entries=4)
def cached_history(
    database: Path, config: Path, stamp: tuple
) -> dict[str, pd.DataFrame]:
    return build_history(database, config)


def history(source: Source) -> dict[str, pd.DataFrame]:
    """Read a versioned aggregate bundle or a versioned live canonical snapshot."""
    if source.is_demo:
        data = {
            name: read_csv(source.demo / "history" / f"{name}.csv", fields, name)
            for name, fields in HISTORY_SCHEMAS.items()
        }
    else:
        stamps = version_of(source.database), version_of(source.config)
        if not all(stamps):
            raise DataIssue(
                "The canonical database or its generation settings are missing."
            )
        try:
            data = cached_history(source.database, source.config, stamps)
        except (duckdb.Error, OSError, ValueError, TypeError):
            raise DataIssue(
                "The canonical snapshot and generation settings could not be verified."
            ) from None
    try:
        for frame in data.values():
            for column in ("month", "cohort_month"):
                if column in frame:
                    frame[column] = pd.to_datetime(frame[column])
    except ValueError:
        raise DataIssue(
            "The historical snapshot contains an invalid reporting date."
        ) from None
    if data["history"].empty:
        raise DataIssue("The snapshot has no complete reporting months.")
    return data


def stage_csv(source: Source, stage: str, name: str) -> pd.DataFrame:
    folder = (
        source.demo / stage if source.is_demo else source.reports / STAGE_DIRS[stage]
    )
    return read_csv(folder / f"{name}.csv", SCHEMAS[stage][name], f"{stage} · {name}")


def stage_json(source: Source, stage: str, name: str) -> dict:
    folder = (
        source.demo / stage if source.is_demo else source.reports / STAGE_DIRS[stage]
    )
    if stage == "model" and not source.is_demo:
        folder = folder.parent
    return read_json(folder / f"{name}.json", META[stage][name], f"{stage} · {name}")


def expected_cutoff(historical: dict[str, pd.DataFrame]) -> pd.Timestamp:
    return historical["history"].month.max() + pd.offsets.MonthBegin()


def checked_stage(
    source: Source, historical: dict[str, pd.DataFrame], stage: str
) -> dict:
    """Reconcile visible stages against the selected history before using summaries."""
    latest = historical["history"].iloc[-1]
    cutoff = expected_cutoff(historical)
    try:
        if stage == "experiment":
            summary = stage_json(source, stage, "summary")
            canonical = historical["assignments"].set_index("variant")
            for horizon in ("assigned", "day_30", "day_60", "day_90"):
                for arm in ("control", "treatment"):
                    n = int(canonical[horizon].get(arm, 0))
                    if int(summary["populations"][horizon][arm]) != n:
                        raise DataIssue(
                            "Experiment allocation does not match the selected snapshot."
                        )
            return summary
        if stage == "model":
            summary = stage_json(source, stage, "current_summary")
            metadata = stage_json(source, stage, "model_metadata")
            if (
                pd.Timestamp(summary["cutoff"]) != cutoff
                or pd.Timestamp(metadata["snapshot_test_end"]) + pd.offsets.MonthBegin()
                != cutoff
                or int(summary["customers"]) != int(latest.closing_subscribers)
                or not np.isclose(summary["total_mrr"], latest.ending_mrr, atol=0.01)
                or not 0
                <= float(summary["expected_mrr_exposure"])
                <= float(latest.ending_mrr)
            ):
                raise DataIssue(
                    "Customer risk artifacts do not match the latest snapshot cutoff and closing stock."
                )
            return {"current": summary, "model": metadata}
        metadata = stage_json(source, stage, "model_metadata")
        observed = stage_csv(source, stage, "historical_monthly")
        canonical = historical["history"]
        if (
            pd.Timestamp(metadata["issuance"]) != cutoff
            or len(observed) != len(canonical)
            or not np.array_equal(pd.to_datetime(observed.month), canonical.month)
            or not np.allclose(
                observed[["closing_subscribers", "ending_mrr", "cash_collections"]],
                canonical[["closing_subscribers", "ending_mrr", "cash_collections"]],
                rtol=0,
                atol=0.01,
            )
        ):
            raise DataIssue(
                "Forecast artifacts do not match the selected snapshot and issuance date."
            )
        return metadata
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        if isinstance(exc, DataIssue):
            raise
        raise DataIssue(f"{stage.title()} metadata could not be verified.") from None
