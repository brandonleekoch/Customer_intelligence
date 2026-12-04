"""Reproduce financial series, temporal forecasts, scenarios and report artifacts."""

import argparse
import json
import logging
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

import duckdb
import pandas as pd

from customer_intelligence.forecasting.backtest import (
    choose_models,
    forward,
    rolling_backtest,
)
from customer_intelligence.forecasting.diagnostics import describe
from customer_intelligence.forecasting.drivers import (
    conditional_simulation,
    historical_assumptions,
    project,
    read_scenarios,
    sensitivity,
)
from customer_intelligence.forecasting.history import current_ml_reference, load_history

LOGGER = logging.getLogger(__name__)


def write_tables(output: Path, tables: dict[str, pd.DataFrame]) -> None:
    """Write compact CSV artifacts for independent inspection and notebook reuse."""
    for name, data in tables.items():
        data.to_csv(output / f"{name}.csv", index=False)


def run(
    database: Path,
    output: Path,
    config: Path | None,
    scenarios: Path | None,
    draws: int,
    seed: int,
    ml_output: Path | None,
) -> None:
    """Build forecasting assets while leaving the canonical snapshot untouched."""
    monthly, plans = load_history(database, config)
    backtest, design = rolling_backtest(monthly, plans)
    selected, evaluation, selection = choose_models(backtest, design)
    point = forward(monthly, plans, selected, backtest)
    current = monthly.iloc[-1]
    issuance = current.month + pd.offsets.MonthBegin()
    available_cases = read_scenarios(scenarios)
    messages = []
    if not selection.qualified.any():
        messages.append(
            "No validation origin available. Last observed is an unvalidated fallback."
        )
    for target, name in selected.items():
        if not point.loc[point.target.eq(target), "status"].eq("ok").all():
            messages.append(
                f"Forward refit unavailable for {target} using {name}; see forward_forecasts.csv."
            )
    messages.extend(
        [
            "Annual seasonal ETS and SARIMA are unsupported with this short history.",
            "Use backtest_predictions.csv status and reason for origin-specific candidate availability.",
        ]
    )

    paths, detail, distributions, trials, assumptions = [], [], [], [], []
    for i, (name, case) in enumerate(available_cases.items()):
        projection, plan_projection = project(plans, case, 12)
        summary, samples = conditional_simulation(plans, case, draws, seed + i)
        paths.append(projection.assign(scenario=name))
        detail.append(plan_projection.assign(scenario=name))
        distributions.append(summary.assign(scenario=name))
        trials.append(
            samples.loc[samples.horizon.isin([3, 6, 12])].assign(scenario=name)
        )
        assumptions.append({"scenario": name, **asdict(case), "seed": seed + i})
    changes, breakeven = sensitivity(plans, available_cases["base"])
    runrate, _ = project(plans, historical_assumptions(plans), 6)
    output.mkdir(parents=True, exist_ok=True)
    metadata = {
        "months": len(monthly),
        "history_start": str(monthly.month.iloc[0].date()),
        "history_end": str(current.month.date()),
        "issuance": str(issuance.date()),
        "selected_models": selected,
        "selection_rule": "complete one-month validation MAE, then candidate order",
        "latest_mrr": float(current.ending_mrr),
        "latest_cash": float(current.cash_collections),
        "total_cash": float(monthly.cash_collections.sum()),
        "latest_subscribers": int(current.closing_subscribers),
        "conditional_retention_breakeven": breakeven,
        "simulation_draws_per_case": draws,
        "random_seed": seed,
        "versions": {
            p: version(p) for p in ("duckdb", "numpy", "pandas", "scipy", "statsmodels")
        },
        "notes": messages,
    }
    if ml_output is not None:
        metadata["ml_exposure_reference"] = current_ml_reference(
            database,
            ml_output,
            issuance,
            metadata["latest_subscribers"],
            metadata["latest_mrr"],
        )
    (output / "model_metadata.json").write_text(
        json.dumps(metadata, indent=2, allow_nan=False) + "\n"
    )
    write_tables(
        output,
        {
            "historical_monthly": monthly,
            "historical_plan": plans,
            "backtest_design": design,
            "backtest_predictions": backtest,
            "forecast_metrics": evaluation,
            "model_selection": selection,
            "forward_forecasts": point,
            "historical_driver_outlook": runrate,
            "scenario_assumptions": pd.DataFrame(assumptions),
            "scenario_projections": pd.concat(paths, ignore_index=True),
            "scenario_plan_projections": pd.concat(detail, ignore_index=True),
            "simulation_summary": pd.concat(distributions, ignore_index=True),
            "sensitivity": changes,
            **describe(monthly),
        },
    )
    landmarks = pd.concat(paths, ignore_index=True)
    summary_tables = {
        "forecast": point.loc[point.horizon.isin([1, 3, 6])],
        "scenarios": landmarks.loc[
            landmarks.horizon.isin([3, 6, 12]),
            [
                "scenario",
                "horizon",
                "closing_subscribers",
                "ending_mrr",
                "cash_collections",
                "cumulative_cash",
            ],
        ],
    }
    if not evaluation.empty:
        summary_tables["selected_holdout"] = evaluation.loc[
            evaluation.selected
            & evaluation.block.eq("holdout")
            & evaluation.horizon.isin([1, 3, 6])
        ]
    report = {
        key: json.loads(
            table.to_json(orient="records", date_format="iso", double_precision=6)
        )
        for key, table in summary_tables.items()
    }
    (output / "portfolio_summary.json").write_text(json.dumps(report, indent=2) + "\n")
    # Keep distribution samples local. Portfolio charts use only landmark draws.
    with duckdb.connect() as con:
        con.register("landmark_trials", pd.concat(trials, ignore_index=True))
        con.execute(
            "COPY landmark_trials TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",
            [str(output / "simulation_landmarks.parquet")],
        )
    from customer_intelligence.forecasting.figures import render

    render(output)
    LOGGER.info(
        "%s observed months; %s; %s draws per scenario.", len(monthly), selected, draws
    )


def main() -> None:
    """Run local forecasting on a canonical DuckDB database."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        type=Path,
        default=Path("data/processed/customer_intelligence.duckdb"),
    )
    parser.add_argument("--config", type=Path, help="Matching generation TOML")
    parser.add_argument(
        "--scenarios",
        type=Path,
        help="Override the three planning cases with a scenario TOML",
    )
    parser.add_argument(
        "--output", type=Path, default=Path("reports/generated-forecast")
    )
    parser.add_argument("--draws", type=int, default=4000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument(
        "--ml-output",
        type=Path,
        help="Optional local Milestone 4 artifacts for current exposure only",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        run(
            args.database,
            args.output,
            args.config,
            args.scenarios,
            args.draws,
            args.seed,
            args.ml_output,
        )
    except (ValueError, TypeError, OSError, duckdb.Error) as exc:
        parser.exit(1, f"Forecasting workflow unavailable: {exc}\n")
