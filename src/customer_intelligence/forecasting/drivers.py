"""Fixed-price subscriber and cash bridges, scenarios and conditional uncertainty."""

import tomllib
from dataclasses import dataclass, replace
from importlib.resources import files
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit, logit
from statsmodels.stats.proportion import proportion_confint

PLANS = ("basic", "pro", "team")
TARGETS = {3: 750_000, 6: 700_000, 12: 625_000}


@dataclass(frozen=True)
class Assumptions:
    """Monthly planned acquisition, plan shares and probabilities by plan."""

    acquisitions: float
    churn: tuple[float, ...]
    failure: tuple[float, ...]
    mix: tuple[float, ...]

    def __post_init__(self) -> None:
        if not np.isfinite(self.acquisitions) or self.acquisitions < 0:
            raise ValueError("Acquisitions must be finite and nonnegative.")
        for values in (self.churn, self.failure, self.mix):
            if (
                len(values) != len(PLANS)
                or not np.isfinite(values).all()
                or min(values) < 0
                or max(values) > 1
            ):
                raise ValueError(
                    "Plan assumptions must contain three probabilities in [0, 1]."
                )
        if not np.isclose(sum(self.mix), 1):
            raise ValueError("Acquisition mix must sum to one.")


def read_scenarios(path: Path | None = None) -> dict[str, Assumptions]:
    """Read the named, transparent planning scenarios."""
    source = path or files(__package__).joinpath("scenarios.toml")
    values = tomllib.loads(source.read_text())
    if set(values) != {"downside", "base", "upside"}:
        raise ValueError("Scenario TOML must define downside, base and upside.")
    return {
        key: Assumptions(
            values[key]["acquisitions"],
            (values[key]["churn"],) * len(PLANS),
            (values[key]["failure"],) * len(PLANS),
            tuple(values[key]["mix"]),
        )
        for key in ("downside", "base", "upside")
    }


def apportion(total: int, mix: tuple[float, ...]) -> np.ndarray:
    """Allocate integer acquisitions by largest fractional remainders."""
    expected = total * np.array(mix)
    counts = np.floor(expected).astype(int)
    leftover = total - counts.sum()
    counts[np.argsort(-(expected - counts), kind="stable")[:leftover]] += 1
    return counts


def ledger(
    opening: np.ndarray,
    new: np.ndarray,
    canceled: np.ndarray,
    failed: np.ndarray,
    prices: np.ndarray,
) -> dict[str, np.ndarray]:
    """Calculate the same subscriber, contractual and cash identities for every path."""
    attempted = opening + new
    if (
        (opening < 0).any()
        or (new < 0).any()
        or (canceled < 0).any()
        or (canceled > opening).any()
    ):
        raise ValueError(
            "Projected cancellations must be between zero and the opening population."
        )
    if (failed < 0).any() or (failed > attempted).any():
        raise ValueError("Failed charges must be between zero and attempted charges.")
    closing = attempted - canceled
    return {
        "opening_subscribers": opening,
        "acquisitions": new,
        "cancellations": canceled,
        "closing_subscribers": closing,
        "opening_mrr": opening * prices,
        "new_mrr": new * prices,
        "churned_mrr": canceled * prices,
        "ending_mrr": closing * prices,
        "payment_attempts": attempted,
        "failed_payments": failed,
        "failed_amount": failed * prices,
        "cash_collections": (attempted - failed) * prices,
        "arr": 12 * closing * prices,
    }


def opening_book(history: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, pd.Timestamp]:
    """Identify the last observed plan stocks, prices and forecast issuance."""
    latest = history.month.max()
    last = history.loc[history.month.eq(latest)].set_index("plan").loc[list(PLANS)]
    return (
        last.closing_subscribers.to_numpy(dtype=int),
        last.price.to_numpy(dtype=float),
        latest + pd.offsets.MonthBegin(),
    )


def historical_assumptions(history: pd.DataFrame) -> Assumptions:
    """Estimate within-origin trailing rates, without consulting future acquisition schedules."""
    recent = history.loc[history.month.isin(history.month.unique()[-3:])]
    totals = recent.groupby("plan").sum(numeric_only=True).reindex(PLANS)
    n = totals.acquisitions.sum()
    cumulative = history.groupby("plan").acquisitions.sum().reindex(PLANS, fill_value=0)
    mix = (
        totals.acquisitions / n
        if n
        else cumulative / cumulative.sum()
        if cumulative.sum()
        else np.full(3, 1 / 3)
    )

    def rate(numerator: str, denominator: str) -> tuple[float, ...]:
        a, b = totals[numerator].to_numpy(), totals[denominator].to_numpy()
        pooled = a.sum() / b.sum() if b.sum() else 0
        return tuple(
            np.divide(a, b, out=np.full(len(PLANS), pooled, dtype=float), where=b > 0)
        )

    return Assumptions(
        float(n / recent.month.nunique()),
        rate("opening_cancellations", "opening_subscribers"),
        rate("failed_payments", "payment_attempts"),
        tuple(mix),
    )


def project(
    history: pd.DataFrame, assumptions: Assumptions, months: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return deterministic integer subscriber paths and expected plan cash collections."""
    opening, prices, issuance = opening_book(history)
    new = apportion(round(assumptions.acquisitions), assumptions.mix)
    rows = []
    for index in range(months):
        canceled = np.rint(opening * assumptions.churn).astype(int)
        failed = (opening + new) * assumptions.failure
        values = ledger(opening, new, canceled, failed, prices)
        frame = pd.DataFrame(values).assign(
            month=issuance + pd.offsets.MonthBegin(index), horizon=index + 1, plan=PLANS
        )
        rows.append(frame)
        opening = values["closing_subscribers"]
    details = pd.concat(rows, ignore_index=True)
    total = details.groupby(["month", "horizon"], as_index=False).sum(numeric_only=True)
    total["contractual_arpu"] = total.ending_mrr / total.closing_subscribers.replace(
        0, np.nan
    )
    total["cumulative_cash"] = total.cash_collections.cumsum()
    return total, details


def conditional_simulation(
    history: pd.DataFrame, assumptions: Assumptions, draws: int, seed: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Propagate shared path assumptions and independent count noise over 12 months."""
    if draws < 1:
        raise ValueError("Monte Carlo requires at least one draw.")
    opening, prices, issuance = opening_book(history)
    rng = np.random.default_rng(seed)
    opening = np.broadcast_to(opening, (draws, len(PLANS))).copy()
    acquisition_rate = rng.gamma(25, assumptions.acquisitions / 25, size=draws)
    mix = np.asarray(assumptions.mix)
    sampled_mix = np.zeros((draws, len(PLANS)))
    sampled_mix[:, mix > 0] = rng.dirichlet(120 * mix[mix > 0], size=draws)
    stress = rng.normal(size=draws)
    common_failure = 0.5 * stress + np.sqrt(0.75) * rng.normal(size=draws)
    churn = expit(logit(np.array(assumptions.churn))[None, :] + 0.20 * stress[:, None])
    failure = expit(
        logit(np.array(assumptions.failure))[None, :] + 0.20 * common_failure[:, None]
    )
    cumulative = np.zeros(draws)
    paths = []
    for horizon in range(1, 13):
        new = rng.multinomial(rng.poisson(acquisition_rate), sampled_mix)
        canceled = rng.binomial(opening, churn)
        failed = rng.binomial(opening + new, failure)
        values = ledger(opening, new, canceled, failed, prices)
        totals = pd.DataFrame(
            {name: value.sum(axis=1) for name, value in values.items()}
        )
        cumulative += totals.cash_collections.to_numpy()
        paths.append(
            totals.assign(
                draw=np.arange(draws),
                horizon=horizon,
                cumulative_cash=cumulative.copy(),
                month=issuance + pd.offsets.MonthBegin(horizon - 1),
            )
        )
        opening = values["closing_subscribers"]
    trials = pd.concat(paths, ignore_index=True)
    rows = []
    for horizon, values in trials.groupby("horizon"):
        target = TARGETS.get(horizon)
        if target is None:
            misses = mc_low = mc_high = np.nan
        else:
            count = int(values.ending_mrr.lt(target).sum())
            misses = count / draws
            mc_low, mc_high = proportion_confint(count, draws, method="wilson")
        for outcome in (
            "ending_mrr",
            "cash_collections",
            "cumulative_cash",
            "closing_subscribers",
        ):
            percentiles = (
                values[outcome].quantile([0.025, 0.10, 0.50, 0.90, 0.975]).tolist()
            )
            rows.append(
                (
                    horizon,
                    values.month.iloc[0],
                    outcome,
                    *percentiles,
                    draws,
                    target if outcome == "ending_mrr" else None,
                    misses if outcome == "ending_mrr" else np.nan,
                    np.sqrt(misses * (1 - misses) / draws)
                    if outcome == "ending_mrr"
                    else np.nan,
                    mc_low if outcome == "ending_mrr" else np.nan,
                    mc_high if outcome == "ending_mrr" else np.nan,
                )
            )
    summary = pd.DataFrame(
        rows,
        columns=[
            "horizon",
            "month",
            "metric",
            "p025",
            "p10",
            "median",
            "p90",
            "p975",
            "draws",
            "hypothetical_target",
            "probability_below_target",
            "monte_carlo_se",
            "monte_carlo_lower",
            "monte_carlo_upper",
        ],
    )
    return summary, trials


def sensitivity(
    history: pd.DataFrame, assumptions: Assumptions
) -> tuple[pd.DataFrame, float | None]:
    """Vary one planning input at a time and calculate conditional retention breakeven."""
    base, _ = project(history, assumptions, 12)
    base_last = base.iloc[-1]
    mix = np.asarray(assumptions.mix)
    results = []
    breakeven = None
    for sign in (-1, 1):
        shift = min(0.10, mix[0] if sign > 0 else mix[1]) * sign
        changes = (
            (
                "Acquisitions",
                sign * 250,
                max(0, assumptions.acquisitions + sign * 250)
                - assumptions.acquisitions,
                replace(
                    assumptions,
                    acquisitions=max(0, assumptions.acquisitions + sign * 250),
                ),
            ),
            (
                "Monthly churn",
                sign * 0.01,
                sign * 0.01,
                replace(
                    assumptions,
                    churn=tuple(
                        np.clip(np.array(assumptions.churn) + sign * 0.01, 0, 1)
                    ),
                ),
            ),
            (
                "Basic to Pro mix",
                sign * 0.10,
                shift,
                replace(assumptions, mix=tuple(mix + [-shift, shift, 0])),
            ),
            (
                "Payment failure",
                sign * 0.02,
                sign * 0.02,
                replace(
                    assumptions,
                    failure=tuple(
                        np.clip(np.array(assumptions.failure) + sign * 0.02, 0, 1)
                    ),
                ),
            ),
        )
        for factor, requested, applied, changed in changes:
            path, _ = project(history, changed, 12)
            last = path.iloc[-1]
            mrr = float(last.ending_mrr - base_last.ending_mrr)
            cash = float(last.cumulative_cash - base_last.cumulative_cash)
            if factor == "Monthly churn":
                applied = float(np.mean(np.array(changed.churn) - assumptions.churn))
            if factor == "Payment failure":
                applied = float(
                    np.mean(np.array(changed.failure) - assumptions.failure)
                )
            results.append((factor, requested, applied, mrr, cash))
            if (
                sign < 0
                and factor == "Monthly churn"
                and base.opening_subscribers.sum()
            ):
                breakeven = cash / base.opening_subscribers.sum()
    return pd.DataFrame(
        results,
        columns=[
            "factor",
            "requested_change",
            "applied_change",
            "ending_mrr_change",
            "cumulative_cash_change",
        ],
    ), breakeven
