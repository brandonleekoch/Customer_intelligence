"""Reproduce the onboarding experiment from a canonical DuckDB snapshot."""

import argparse
import json
import logging
from dataclasses import asdict
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from customer_intelligence.experimentation.adjustment import adjusted
from customer_intelligence.experimentation.dataset import load
from customer_intelligence.experimentation.inference import (
    allocation,
    arms,
    balance,
    binary,
    bootstrap_mean,
    continuous,
    holm,
    subgroups,
)
from customer_intelligence.experimentation.planning import (
    decision,
    impact,
    planning_tables,
)
from customer_intelligence.experimentation.survival import survival_tables

LOGGER = logging.getLogger(__name__)
COUNT_METRICS = (
    "events_30",
    "sessions_30",
    "searches_30",
    "exports_30",
    "tickets_30",
    "charges_30",
    "failures_30",
    "cash_30",
)
SECONDARY = ("events_30", "retained_60", "retained_90")


def analyze(frame: pd.DataFrame, repeats: int) -> tuple[dict, dict[str, pd.DataFrame]]:
    """Return computed experiment tables and decision metadata."""
    populations = {"assigned": allocation(frame)}
    for day in (30, 60, 90):
        populations[f"day_{day}"] = allocation(frame.loc[frame[f"eligible_{day}"]])

    estimates = {
        outcome: binary(*arms(frame, outcome))
        for outcome in (
            "activated",
            "retained_60",
            "retained_90",
            "any_ticket",
            "any_failure",
        )
    }
    distributions = []
    event_draws = np.array([])
    for i, outcome in enumerate(COUNT_METRICS):
        groups = arms(frame, outcome)
        draws = (
            bootstrap_mean(*groups, repeats, seed=2026 + i)
            if all(len(x) for x in groups)
            else np.array([])
        )
        estimates[outcome] = continuous(*groups, draws)
        if outcome == "events_30":
            event_draws = draws
        for variant, values in zip(("control", "treatment"), groups, strict=True):
            if len(values):
                q99 = np.quantile(values, 0.99)
                distributions.append(
                    (
                        outcome,
                        variant,
                        len(values),
                        float(values.mean()),
                        float(np.median(values)),
                        float(q99),
                        float(values.max()),
                        float(np.minimum(values, q99).mean()),
                    )
                )

    table = pd.DataFrame.from_dict(
        {key: asdict(value) for key, value in estimates.items()}, orient="index"
    )
    table.index.name = "outcome"
    table["holm_p_value"] = holm(table.loc[list(SECONDARY), "p_value"])
    table["family"] = [
        "primary"
        if key == "activated"
        else "secondary"
        if key in SECONDARY
        else "exploratory"
        for key in table.index
    ]
    guards = {
        name: binary(*arms(frame, name), alpha=0.10)
        for name in ("any_ticket", "any_failure", "retained_90")
    }
    guard_table = pd.DataFrame.from_dict(
        {key: asdict(value) for key, value in guards.items()}, orient="index"
    )
    guard_table.index.name = "outcome"
    guard_table["safety_margin"] = [0.02, 0.02, -0.01]
    guard_table["bound_used"] = ["upper", "upper", "lower"]

    km, survival_points, logrank = survival_tables(frame)
    regression, interaction = adjusted(frame)
    sizes, power_curves = planning_tables()
    metadata = {
        "populations": populations,
        "bootstrap_repeats": repeats,
        "survival": logrank,
        "decision": decision(
            estimates["activated"], guards, any(p["flag"] for p in populations.values())
        ),
    }
    return metadata, {
        "population": pd.DataFrame.from_dict(populations, orient="index")
        .rename_axis("horizon")
        .reset_index(),
        "balance": balance(frame),
        "effects": table.reset_index(),
        "guardrails": guard_table.reset_index(),
        "subgroups": subgroups(frame),
        "interactions": interaction,
        "adjusted": regression,
        "planning_sample_size": sizes,
        "planning_curves": power_curves,
        "survival_curve": km,
        "survival_at_days": survival_points,
        "bootstrap_events": pd.DataFrame({"effect": event_draws}),
        "distributions": pd.DataFrame(
            distributions,
            columns=[
                "outcome",
                "variant",
                "n",
                "mean",
                "median",
                "p99",
                "max",
                "p99_capped_mean",
            ],
        ),
        "business_impact": impact(estimates["activated"], estimates["retained_90"]),
    }


def export(
    database: Path, output: Path, config: Path | None = None, repeats: int = 1000
) -> None:
    """Run the experiment and save data, summaries, and reproducible portfolio figures."""
    if repeats < 1:
        raise ValueError("Bootstrap repeats must be positive.")
    import matplotlib

    matplotlib.use("Agg")
    from customer_intelligence.experimentation.figures import save_figures

    frame = load(database, config)
    meta, tables = analyze(frame, repeats)
    output.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(output / f"{name}.csv", index=False)
    with duckdb.connect() as con:
        con.register("experiment_customers", frame)
        con.execute(
            "COPY experiment_customers TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",
            [str(output / "experiment_customers.parquet")],
        )
    (output / "summary.json").write_text(
        json.dumps(meta, indent=2, allow_nan=False) + "\n"
    )
    save_figures(tables, output / "figures")
    LOGGER.info("%s assignments. %s.", len(frame), meta["decision"])


def main() -> None:
    """Run the experiment from a read-only analytical snapshot."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        type=Path,
        default=Path("data/processed/customer_intelligence.duckdb"),
    )
    parser.add_argument(
        "--config", type=Path, help="Matching snapshot TOML (inferred by default)"
    )
    parser.add_argument(
        "--output", type=Path, default=Path("reports/generated-experiment")
    )
    parser.add_argument("--bootstrap-repeats", type=int, default=1000)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        export(args.database, args.output, args.config, args.bootstrap_repeats)
    except (duckdb.Error, ValueError, OSError) as exc:
        parser.exit(1, f"Experiment failed: {exc}\n")
