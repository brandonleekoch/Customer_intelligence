"""Small-frame presentation transformations and reuse of prior milestone calculators."""

from datetime import date

import numpy as np
import pandas as pd

from customer_intelligence.experimentation.planning import power, required_sample
from customer_intelligence.forecasting.drivers import Assumptions, project
from dashboard.services.data import TENURE_BANDS

COUNT_COLUMNS = (
    "acquisitions",
    "cancellations",
    "opening_subscribers",
    "active_subscribers",
    "opening_cancellations",
    "exposed_subscribers",
    "mau",
    "subscriber_days",
    "events",
    "tickets",
)
METRIC_NAMES = {
    "acquisitions": "Acquisitions",
    "cancellations": "Cancellations",
    "active_subscribers": "Active subscribers",
    "mau": "Monthly active users",
    "events_per_30_days": "Events per 30 active days",
    "tickets": "Support tickets",
    "churn_rate": "Churn rate",
    "retention_rate": "Opening-cohort retention",
    "ending_mrr": "Ending MRR",
    "arr": "Annualized recurring revenue",
    "cash_collections": "Cash collections",
    "arpu": "Contractual ARPU",
    "payment_failure_rate": "Payment failure rate",
    "failed_amount": "Failed payment amount",
    "beginning_mrr": "Beginning MRR",
    "new_mrr": "New MRR",
    "churned_mrr": "Churned MRR",
    "closing_subscribers": "Closing subscribers",
}
PERCENT = {"churn_rate", "retention_rate", "payment_failure_rate"}
CURRENCY = {
    "ending_mrr",
    "arr",
    "cash_collections",
    "arpu",
    "failed_amount",
    "beginning_mrr",
    "new_mrr",
    "churned_mrr",
    "opening_mrr",
}


def date_slice(
    frame: pd.DataFrame, window: tuple[date, date], column: str = "month"
) -> pd.DataFrame:
    """Include each report month selected by its month-start label."""
    return frame.loc[
        frame[column].between(pd.Timestamp(window[0]), pd.Timestamp(window[1]))
    ].copy()


def monthly_slice(
    data: dict[str, pd.DataFrame], window: tuple[date, date], plan: str, region: str
) -> pd.DataFrame:
    """Use exactly one canonical rollup for a financial filter combination."""
    frame = data["monthly"]
    return date_slice(frame.loc[frame.plan.eq(plan) & frame.region.eq(region)], window)


def customer_slice(
    data, window, plan="All", region="All", tenure="All"
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Aggregate disjoint customer-month cells, then recompute denominator-weighted rates."""
    frame = date_slice(data["customers"], window)
    for field, value in (("plan", plan), ("region", region), ("tenure", tenure)):
        if value != "All":
            frame = frame.loc[frame[field].eq(value)]
    if frame.empty:
        return frame, pd.DataFrame()
    months = date_slice(data["history"], window).month
    grouped = (
        frame.groupby("month")[list(COUNT_COLUMNS)]
        .sum()
        .reindex(months, fill_value=0)
        .reset_index()
    )
    grouped["churn_rate"] = (
        grouped.opening_cancellations / grouped.opening_subscribers.replace(0, np.nan)
    )
    grouped["retention_rate"] = 1 - grouped.churn_rate
    grouped["events_per_30_days"] = (
        30 * grouped.events / grouped.subscriber_days.replace(0, np.nan)
    )
    return frame, grouped


def cohort_slice(data, window, plan="All", region="All", tenure="All") -> pd.DataFrame:
    """Filter observed cohort cells without dividing survivors by a filtered risk set."""
    frame = data["cohorts"]
    frame = date_slice(
        frame.loc[frame.plan.eq(plan) & frame.region.eq(region)], window, "cohort_month"
    )
    frame = frame.loc[frame.month.le(pd.Timestamp(window[1]))].copy()
    if tenure != "All":
        band = pd.cut(
            frame.lifecycle_month, [-1, 2, 5, 11, np.inf], labels=TENURE_BANDS
        )
        frame = frame.loc[band.eq(tenure)].copy()
    frame["retention"] = frame.retained / frame.cohort_size.replace(0, np.nan)
    return frame


def power_case(
    baseline: float, effect: float, arm: int, target: float, alpha: float
) -> tuple:
    """Apply the original two-sided, independent-proportions power calculator."""
    return required_sample(baseline, effect, target, alpha), power(
        baseline, effect, arm, alpha
    )


def scenario_case(plans, acquisitions, churn, failure, basic, pro, horizon):
    """Project an assumption set using the Milestone 5 integer subscriber ledger."""
    team = 100 - basic - pro
    if team < 0:
        raise ValueError("Basic and Pro shares must add up to at most 100%.")
    case = Assumptions(
        acquisitions, (churn,) * 3, (failure,) * 3, (basic / 100, pro / 100, team / 100)
    )
    return project(plans, case, horizon)[0]


def outreach_case(
    exposure: float, contacts: int, cost: float, effectiveness: float
) -> tuple:
    """Apply explicit hypothetical effectiveness to the ranked exposure."""
    preserved = exposure * effectiveness
    return preserved, preserved - contacts * cost
