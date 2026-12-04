"""Customer-level Kaplan–Meier and log-rank estimates with right-censoring."""

import numpy as np
import pandas as pd
from scipy.stats import chi2, norm


def kaplan_meier(time: np.ndarray, event: np.ndarray) -> pd.DataFrame:
    """Compute the product-limit estimate with pointwise log-log Greenwood intervals."""
    if len(time) != len(event) or not np.isfinite(time).all() or np.any(time < 0):
        raise ValueError("Survival requires aligned nonnegative finite durations.")
    order = np.argsort(time, kind="stable")
    days, first, observed = np.unique(
        time[order], return_index=True, return_counts=True
    )
    ordered_events = event[order].astype(int)
    cancellations = (
        np.add.reduceat(ordered_events, first)
        if len(first)
        else np.array([], dtype=int)
    )
    risk = len(time) - first
    survival = np.cumprod(1 - cancellations / risk)
    term = np.divide(
        cancellations,
        risk * (risk - cancellations),
        out=np.zeros(len(risk)),
        where=risk > cancellations,
    )
    greenwood = term.cumsum()
    lower, upper = survival.copy(), survival.copy()
    middle = (survival > 0) & (survival < 1)
    log_survival = np.log(survival[middle])
    center = np.log(-log_survival)
    delta = norm.ppf(0.975) * np.sqrt(greenwood[middle]) / abs(log_survival)
    lower[middle] = np.exp(-np.exp(center + delta))
    upper[middle] = np.exp(-np.exp(center - delta))
    return pd.DataFrame(
        {
            "days": days,
            "at_risk": risk,
            "cancellations": cancellations,
            "censored": observed - cancellations,
            "survival": survival,
            "lower": lower,
            "upper": upper,
        }
    )


def logrank(time: np.ndarray, event: np.ndarray, treated: np.ndarray) -> float | None:
    """Return the two-arm log-rank p-value using hypergeometric tied-event variance."""
    days = np.unique(time[event])
    n_t = treated.sum()
    n_c = len(treated) - n_t
    if not len(days) or not n_c or not n_t:
        return None
    rt = n_t - np.searchsorted(np.sort(time[treated]), days)
    rc = n_c - np.searchsorted(np.sort(time[~treated]), days)
    nt = np.bincount(np.searchsorted(days, time[event & treated]), minlength=len(days))
    nc = np.bincount(np.searchsorted(days, time[event & ~treated]), minlength=len(days))
    risk, canceled = rt + rc, nt + nc
    exp = canceled * rt / risk
    variance = np.divide(
        rt.astype(float) * rc * canceled * (risk - canceled),
        (risk.astype(float) ** 2) * (risk - 1),
        out=np.zeros(len(days)),
        where=risk > 1,
    ).sum()
    return float(chi2.sf((nt - exp).sum() ** 2 / variance, 1)) if variance > 0 else None


def survival_tables(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Produce survival curves, selected-day estimates and log-rank diagnostics."""
    curves, selected, groups = [], [], {}
    for variant in ("control", "treatment"):
        subset = frame.loc[frame.variant.eq(variant)]
        time = subset.survival_days.to_numpy(dtype=float)
        event = subset.canceled.to_numpy(dtype=bool)
        curve = kaplan_meier(time, event)
        curves.append(curve.assign(variant=variant))
        crossed = curve.loc[curve.survival.le(0.5), "days"]
        groups[variant] = {
            "assignments": len(subset),
            "cancellations": int(event.sum()),
            "administratively_censored": int(len(event) - event.sum()),
            "median_days": None if crossed.empty else float(crossed.iloc[0]),
        }
        for day in (30, 60, 90, 180, 365):
            prior = curve.loc[curve.days.le(day)]
            risk = int((time >= day).sum())
            if not risk:
                values = [None, None, None]
            else:
                values = (
                    [1.0, 1.0, 1.0]
                    if prior.empty
                    else prior.iloc[-1][["survival", "lower", "upper"]].tolist()
                )
            selected.append((variant, day, risk, *values))
    p_value = logrank(
        frame.survival_days.to_numpy(dtype=float),
        frame.canceled.to_numpy(dtype=bool),
        frame.variant.eq("treatment").to_numpy(),
    )
    return (
        pd.concat(curves, ignore_index=True),
        pd.DataFrame(
            selected,
            columns=["variant", "days", "at_risk", "survival", "lower", "upper"],
        ),
        {"arms": groups, "logrank_p_value": p_value},
    )
