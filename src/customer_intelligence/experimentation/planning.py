"""Pre-experiment power calculations and financial sensitivity."""

import pandas as pd
from scipy.optimize import brentq
from statsmodels.stats.proportion import power_proportions_2indep

from customer_intelligence.experimentation.inference import Estimate


def power(baseline: float, effect: float, n_per_arm: int, alpha: float = 0.05) -> float:
    """Normal approximation for independent equal-arm proportions, two-sided."""
    if (
        not 0 < baseline < 1
        or not 0 < baseline + effect < 1
        or n_per_arm < 1
        or not 0 < alpha < 1
    ):
        raise ValueError(
            "Power requires interior probabilities, positive sample size and valid alpha."
        )
    return float(
        power_proportions_2indep(
            effect, baseline, n_per_arm, alpha=alpha, return_results=False
        )
    )


def required_sample(
    baseline: float, effect: float, target: float = 0.8, alpha: float = 0.05
) -> int:
    """Return the smallest integer arm size reaching target approximate power."""
    if effect == 0 or not alpha < target < 1:
        raise ValueError(
            "Choose a nonzero effect and target power between alpha and one."
        )
    if power(baseline, effect, 1, alpha) >= target:
        return 1
    low, high = 1, 2
    while power(baseline, effect, high, alpha) < target:
        low, high = high, high * 2
    while high - low > 1:
        mid = (low + high) // 2
        if power(baseline, effect, mid, alpha) >= target:
            high = mid
        else:
            low = mid
    return high


def mde(
    baseline: float, n_per_arm: int, target: float = 0.8, alpha: float = 0.05
) -> float | None:
    """Solve for the minimum detectable positive absolute effect, when feasible."""
    if not alpha < target < 1:
        raise ValueError("Target power must be between alpha and one.")
    upper = 1.0 - baseline - 1e-10
    if power(baseline, upper, n_per_arm, alpha) < target:
        return None
    return float(
        brentq(
            lambda effect: power(baseline, effect, n_per_arm, alpha) - target, 0, upper
        )
    )


def planning_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Provide baseline, power and sample-size sensitivity grids."""
    sizes = pd.DataFrame(
        [
            (baseline, effect, target, required_sample(baseline, effect, target))
            for baseline in (0.3, 0.5, 0.7)
            for effect in (0.01, 0.02, 0.03, 0.05)
            for target in (0.8, 0.9)
        ],
        columns=["baseline", "effect", "target_power", "n_per_arm"],
    )
    curves = pd.DataFrame(
        [
            (
                baseline,
                n,
                mde(baseline, n),
                mde(baseline, n, 0.9),
                power(baseline, 0.02, n),
            )
            for baseline in (0.3, 0.5, 0.7)
            for n in (
                250,
                500,
                1000,
                2000,
                4000,
                6000,
                8000,
                10_000,
                15_000,
                20_000,
                25_000,
            )
        ],
        columns=["baseline", "n_per_arm", "mde_80", "mde_90", "power_at_2pp"],
    )
    return sizes, curves


def impact(
    activation: Estimate, retention: Estimate, population: int = 10_000
) -> pd.DataFrame:
    """Scale absolute effects to one hypothetical rollout cohort and contribution period."""
    rows = []
    for label, estimate, multiplier, cost_total in (
        ("Incremental activated", activation, population, 0),
        ("Incremental retained at day 90", retention, population, 0),
        ("One month MRR preserved (USD)", retention, population * 35, 0),
        ("Break-even cost per assigned customer (USD)", retention, 35 * 0.80, 0),
        *(
            (
                f"Net contribution at ${cost:.2f} per customer (USD)",
                retention,
                population * 35 * 0.80,
                cost * population,
            )
            for cost in (0.10, 0.20, 0.50, 1.00)
        ),
    ):
        values = [
            None if value is None else multiplier * value - cost_total
            for value in (estimate.effect, estimate.lower, estimate.upper)
        ]
        rows.append((label, population, *values))
    return pd.DataFrame(
        rows, columns=["metric", "rollout_customers", "estimate", "lower", "upper"]
    )


def decision(activation: Estimate, guards: dict[str, Estimate], srm: bool) -> str:
    """Apply the prespecified efficacy, allocation and safety decision rules."""
    harmful = (
        (guards["any_ticket"].lower is not None and guards["any_ticket"].lower > 0.02)
        or (
            guards["any_failure"].lower is not None
            and guards["any_failure"].lower > 0.02
        )
        or (
            guards["retained_90"].upper is not None
            and guards["retained_90"].upper < -0.01
        )
    )
    if harmful or (activation.upper is not None and activation.upper < 0.02):
        return "Recommend against rollout"
    ticket_upper = guards["any_ticket"].upper
    failure_upper = guards["any_failure"].upper
    retention_lower = guards["retained_90"].lower
    safe = (
        ticket_upper is not None
        and ticket_upper < 0.02
        and failure_upper is not None
        and failure_upper < 0.02
        and retention_lower is not None
        and retention_lower > -0.01
    )
    if not srm and safe and activation.lower is not None and activation.lower > 0.02:
        return "Recommend rollout"
    return "Recommend continued experimentation"
