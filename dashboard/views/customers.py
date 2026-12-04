"""Interactive customer trends and acquisition-cohort retention."""

import streamlit as st

from dashboard.components.controls import history_filters
from dashboard.components.ui import (
    bars,
    count,
    download,
    heatmap,
    percent,
    section,
    title,
    trend,
)
from dashboard.services.metrics import cohort_slice, customer_slice


def render(source, data):
    title(
        "Customer analytics",
        "Explore who joined, how customers use the product, and when they leave.",
        "Observed customer-month data",
    )
    window, plan, region, tenure = history_filters(data, "customers", tenure=True)
    cells, months = customer_slice(data, window, plan, region, tenure)
    if months.empty:
        st.info(
            "No customer exposure matches these filters. Widen the date range or select another segment."
        )
        return
    from dashboard.components.ui import cards

    latest = months.iloc[-1]
    cards(
        (
            "New customers",
            count(months.acquisitions.sum()),
            "Acquired in selected months",
        ),
        (
            "Monthly active users",
            count(latest.mau),
            f"{latest.month:%b %Y} · at least one event",
        ),
        (
            "Opening-cohort churn",
            percent(latest.churn_rate, 2),
            f"{latest.month:%b %Y} · weighted by opening stock",
        ),
        ("Support tickets", count(months.tickets.sum()), "Opened in selected months"),
    )
    left, right = st.columns(2)
    with left, st.container(border=True):
        section("Acquisition & cancellations")
        trend(months, ["acquisitions", "cancellations"], "customer-movement")
    with right, st.container(border=True):
        section("Acquisition mix")
        dim = st.radio(
            "Break down by", ["Plan", "Region"], horizontal=True, key="customer-mix"
        )
        bucket = dim.lower()
        mix = cells.groupby(bucket, as_index=False).acquisitions.sum()
        bars(mix, bucket, "acquisitions", "customer-acq")
    left, right = st.columns(2)
    with left, st.container(border=True):
        section("Active users & support")
        trend(months, ["mau", "tickets"], "customer-activity")
    with right, st.container(border=True):
        section("Engagement intensity")
        trend(months, ["events_per_30_days"], "customer-engagement")
    with st.container(border=True):
        section(
            "Churn & retention",
            "Rates use the opening subscriber cohort for each filtered month.",
        )
        metric = st.radio(
            "Rate", ["Churn", "Retention"], horizontal=True, key="customer-rate"
        )
        trend(
            months,
            ["churn_rate" if metric == "Churn" else "retention_rate"],
            "customer-retention-rate",
            height=235,
        )
    section(
        "Acquisition cohort retention",
        "Denominator is the original cohort under the plan and region filters.",
    )
    cohorts = cohort_slice(data, window, plan, region, tenure)
    if cohorts.empty:
        st.info(
            "There are no observed cohort cells within these dates and tenure bands."
        )
    else:
        heatmap(cohorts, "customer-cohort")
        download(cohorts, "cohort_retention", "Download cohort CSV")
    with st.expander("Metric definitions"):
        st.markdown(
            "- **MAU:** exposed customers with at least one event in the month.\n"
            "- **Engagement intensity:** events divided by active service days, scaled to 30 days.\n"
            "- **Churn and opening-cohort retention:** cancellations from the opening subscriber cohort and its complement.\n"
            "- **Tenure:** elapsed reporting months since acquisition. Rates are computed from summed counts, while cohort retention uses the original acquisition cohort."
        )
    download(months, "customer_monthly", "Download monthly customer CSV")
