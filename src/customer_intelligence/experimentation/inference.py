"""Randomization diagnostics and unadjusted treatment-effect inference."""

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import confint_proportions_2indep, proportions_ztest

BASELINES = ("plan", "region", "cohort")


@dataclass(frozen=True)
class Estimate:
    """Treatment-minus-control effect, aligned arm summaries and uncertainty."""

    n_control: int
    n_treatment: int
    control: float | None = None
    treatment: float | None = None
    effect: float | None = None
    relative: float | None = None
    lower: float | None = None
    upper: float | None = None
    p_value: float | None = None
    test: str | None = None
    successes_control: int | None = None
    successes_treatment: int | None = None


def arms(frame: pd.DataFrame, outcome: str) -> tuple[np.ndarray, np.ndarray]:
    """Select each arm's observed customers for the given outcome horizon."""
    return tuple(
        frame.loc[frame.variant.eq(group), outcome].dropna().to_numpy(dtype=float)
        for group in ("control", "treatment")
    )


def binary(control: np.ndarray, treatment: np.ndarray, alpha: float = 0.05) -> Estimate:
    """Test a binary outcome and compute a Newcombe interval for its risk difference."""
    n_control, n_treatment = len(control), len(treatment)
    sc, st = int(control.sum()), int(treatment.sum())
    pc = sc / n_control if n_control else None
    pt = st / n_treatment if n_treatment else None
    base = Estimate(
        n_control, n_treatment, pc, pt, successes_control=sc, successes_treatment=st
    )
    if pc is None or pt is None:
        return base
    pooled = (sc + st) / (n_control + n_treatment)
    expected = [
        n * probability
        for n in (n_control, n_treatment)
        for probability in (pooled, 1 - pooled)
    ]
    if min(expected) < 5:
        p_value = stats.fisher_exact(
            [[st, n_treatment - st], [sc, n_control - sc]]
        ).pvalue
        test = "Fisher exact"
    else:
        _, p_value = proportions_ztest([st, sc], [n_treatment, n_control])
        test = "Two-proportion z"
    lower, upper = confint_proportions_2indep(
        st, n_treatment, sc, n_control, method="newcomb", compare="diff", alpha=alpha
    )
    return Estimate(
        n_control,
        n_treatment,
        pc,
        pt,
        pt - pc,
        (pt - pc) / pc if pc else None,
        lower,
        upper,
        float(p_value),
        test,
        sc,
        st,
    )


def bootstrap_mean(
    control: np.ndarray, treatment: np.ndarray, repeats: int = 1000, seed: int = 2026
) -> np.ndarray:
    """Resample individual customers within each arm, using bounded working memory."""
    if min(len(control), len(treatment), repeats) < 1:
        raise ValueError("Bootstrap requires two nonempty arms and positive repeats.")
    rng = np.random.default_rng(seed)
    draws = np.empty(repeats)
    batch = max(1, 400_000 // max(len(control), len(treatment)))
    for start in range(0, repeats, batch):
        count = min(batch, repeats - start)
        draws[start : start + count] = rng.choice(
            treatment, size=(count, len(treatment))
        ).mean(axis=1) - rng.choice(control, size=(count, len(control))).mean(axis=1)
    return draws


def continuous(
    control: np.ndarray, treatment: np.ndarray, draws: np.ndarray
) -> Estimate:
    """Compare customer means with Welch's test and a percentile bootstrap interval."""
    n_control, n_treatment = len(control), len(treatment)
    pc = float(control.mean()) if n_control else None
    pt = float(treatment.mean()) if n_treatment else None
    if pc is None or pt is None:
        return Estimate(n_control, n_treatment, pc, pt)
    p_value = None
    if min(n_control, n_treatment) > 1:
        vc, vt = control.var(ddof=1), treatment.var(ddof=1)
        if vc + vt > 0:
            p_value = float(stats.ttest_ind(treatment, control, equal_var=False).pvalue)
        elif pc == pt:
            p_value = 1.0
    lower, upper = (
        np.quantile(draws, [0.025, 0.975])
        if min(n_control, n_treatment) > 1
        else (None, None)
    )
    return Estimate(
        n_control,
        n_treatment,
        pc,
        pt,
        pt - pc,
        (pt - pc) / pc if pc else None,
        lower,
        upper,
        p_value,
        "Welch" if p_value is not None else None,
    )


def allocation(frame: pd.DataFrame) -> dict[str, float | int | bool | None]:
    """Compare allocation with the intended equal split using an exact binomial SRM test."""
    n = len(frame)
    count = int(frame.variant.eq("treatment").sum())
    p_value = float(stats.binomtest(count, n, p=0.5).pvalue) if n else None
    return {
        "control": n - count,
        "treatment": count,
        "treatment_share": count / n if n else None,
        "p_value": p_value,
        "flag": p_value is not None and p_value < 0.01,
    }


def balance(frame: pd.DataFrame) -> pd.DataFrame:
    """Standardized differences for baseline category indicators by assignment."""
    rows = []
    for name in BASELINES:
        for level in sorted(frame[name].unique()):
            c, t = arms(frame.assign(indicator=frame[name].eq(level)), "indicator")
            pc, pt = (x.mean() if len(x) else math.nan for x in (c, t))
            sd = math.sqrt((pc * (1 - pc) + pt * (1 - pt)) / 2)
            smd = (pt - pc) / sd if sd > 0 else (0.0 if pc == pt else math.nan)
            rows.append((name, str(level)[:10], len(c), len(t), pc, pt, smd))
    return pd.DataFrame(
        rows,
        columns=[
            "covariate",
            "level",
            "n_control",
            "n_treatment",
            "control",
            "treatment",
            "smd",
        ],
    )


def holm(p_values: pd.Series) -> pd.Series:
    """Adjust the full prespecified family, conservatively counting unavailable tests."""
    adjusted = multipletests(p_values.fillna(1), method="holm")[1]
    return pd.Series(adjusted, index=p_values.index).where(p_values.notna())


def subgroups(frame: pd.DataFrame) -> pd.DataFrame:
    """Compute exploratory activation risk differences and intervals by baseline stratum."""
    rows = []
    for name in BASELINES:
        for level, part in frame.groupby(name, sort=True, observed=True):
            rows.append(
                {
                    "covariate": name,
                    "level": str(level)[:10],
                    **asdict(binary(*arms(part, "activated"))),
                }
            )
    return pd.DataFrame(rows)
