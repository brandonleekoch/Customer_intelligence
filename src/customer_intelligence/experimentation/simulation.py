"""Repeated seeded generator runs for null calibration and positive-effect recovery."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from statsmodels.stats.proportion import proportion_confint

from customer_intelligence.data.pipeline import build, generate
from customer_intelligence.experimentation.dataset import load
from customer_intelligence.experimentation.inference import arms, binary


def simulate(
    repetitions: int, customers: int, positive_lift: float, output: Path
) -> pd.DataFrame:
    """Run paired seed scenarios through canonical build and fixed-window activation inference."""
    if repetitions < 1 or customers < 2 or not 0 < positive_lift <= 1:
        raise ValueError(
            "Use positive repetitions, at least two customers and lift in (0, 1]."
        )
    rows = []
    with TemporaryDirectory() as temp:
        base = Path(temp)
        for lift in (0.0, positive_lift):
            for seed in range(7100, 7100 + repetitions):
                config = (
                    f"seed = {seed}\ncustomers = {customers}\nmonths = 6\nstart = 2024-01-01\n"
                    f"events_per_month = 9\ntreatment_lift = {lift}\nmissing_rate = 0.03\n"
                    "duplicate_rate = 0.005\n"
                ).encode()
                generate(base / "raw", config)
                build(base / "raw", base / "processed")
                frame = load(base / "processed" / "customer_intelligence.duckdb")
                result = binary(*arms(frame, "activated"))
                if result.p_value is not None:
                    rows.append(
                        (
                            lift,
                            seed,
                            result.effect,
                            result.lower,
                            result.upper,
                            result.p_value,
                        )
                    )
    results = pd.DataFrame(
        rows, columns=["configured_lift", "seed", "effect", "lower", "upper", "p_value"]
    )
    results["reject"] = results.p_value.lt(0.05)
    results["covers_zero"] = results.lower.le(0) & results.upper.ge(0)
    summary = []
    for lift, group in results.groupby("configured_lift"):
        rejected = int(group.reject.sum())
        covered = int(group.covers_zero.sum())
        mc_low, mc_high = proportion_confint(rejected, len(group), method="wilson")
        coverage_low, coverage_high = proportion_confint(
            covered, len(group), method="wilson"
        )
        summary.append(
            (
                lift,
                len(group),
                group.effect.mean(),
                rejected / len(group),
                mc_low,
                mc_high,
                covered / len(group) if lift == 0 else None,
                coverage_low if lift == 0 else None,
                coverage_high if lift == 0 else None,
            )
        )
    table = pd.DataFrame(
        summary,
        columns=[
            "configured_lift",
            "runs",
            "mean_activation_effect",
            "rejection_rate",
            "rejection_mc_lower",
            "rejection_mc_upper",
            "null_coverage",
            "coverage_mc_lower",
            "coverage_mc_upper",
        ],
    )
    output.mkdir(parents=True, exist_ok=True)
    results.to_csv(output / "simulation_runs.csv", index=False)
    table.to_csv(output / "simulation_summary.csv", index=False)
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=32)
    parser.add_argument("--customers", type=int, default=480)
    parser.add_argument("--positive-lift", type=float, default=0.35)
    parser.add_argument(
        "--output", type=Path, default=Path("reports/generated-experiment")
    )
    args = parser.parse_args()
    print(
        simulate(
            args.repeats, args.customers, args.positive_lift, args.output
        ).to_string(index=False)
    )


if __name__ == "__main__":
    main()
