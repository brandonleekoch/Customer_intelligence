"""Interactive revenue intelligence under canonical Milestone 2 definitions."""

import plotly.graph_objects as go
import streamlit as st

from dashboard.components.controls import history_filters
from dashboard.components.ui import (
    BLUE,
    ORANGE,
    TEAL,
    bars,
    cards,
    chart,
    download,
    money,
    percent,
    section,
    title,
    trend,
)
from dashboard.services.metrics import monthly_slice


def render(source, data):
    title(
        "Revenue intelligence",
        "Separate contractual run rate from cash received and reconcile every monthly MRR movement.",
        "Observed financial data · USD",
    )
    window, plan, region = history_filters(data, "revenue")
    monthly = monthly_slice(data, window, plan, region)
    if monthly.empty:
        st.info("No monthly revenue rows match this plan and region.")
        return
    last = monthly.iloc[-1]
    cards(
        (
            "Ending MRR",
            money(last.ending_mrr),
            f"{last.month:%b %Y} · contract run rate",
        ),
        ("Annualized recurring revenue", money(last.arr), "12 × ending MRR"),
        (
            "Cash collections",
            money(monthly.cash_collections.sum()),
            "Across selected months",
        ),
        ("Contractual ARPU", money(last.arpu), "MRR per closing subscriber"),
    )
    left, right = st.columns([1.4, 1])
    with left, st.container(border=True):
        section("Recurring revenue & cash")
        trend(monthly, ["ending_mrr", "cash_collections"], "revenue-mrr")
    with right, st.container(border=True):
        section("Payment performance")
        metric = st.radio(
            "Payment metric",
            ["Failure rate", "Failed amount"],
            horizontal=True,
            key="revenue-payment",
        )
        trend(
            monthly,
            ["payment_failure_rate" if metric == "Failure rate" else "failed_amount"],
            "revenue-payment-chart",
        )
        st.caption(
            f"Latest failure rate {percent(last.payment_failure_rate, 2)} · {money(last.failed_amount)} in unsuccessful attempts."
        )
    section(
        "MRR movement",
        "Beginning MRR plus new MRR, less canceled MRR, equals ending MRR.",
    )
    dates = monthly.month.dt.date.tolist()
    month = st.selectbox(
        "Movement month",
        dates,
        index=len(dates) - 1,
        format_func=lambda d: d.strftime("%B %Y"),
    )
    row = monthly.loc[monthly.month.dt.date.eq(month)].iloc[0]
    fig = go.Figure(
        go.Waterfall(
            x=["Beginning MRR", "New MRR", "Churned MRR", "Ending MRR"],
            y=[row.beginning_mrr, row.new_mrr, -row.churned_mrr, 0],
            measure=["absolute", "relative", "relative", "total"],
            text=[
                money(row.beginning_mrr),
                money(row.new_mrr),
                money(-row.churned_mrr),
                money(row.ending_mrr),
            ],
            textposition="outside",
            increasing=dict(marker=dict(color=TEAL)),
            decreasing=dict(marker=dict(color=ORANGE)),
            totals=dict(marker=dict(color=BLUE)),
        )
    )
    chart(fig, key="mrr-bridge", y_format="$,.0f", height=315, zero=True)
    st.caption(
        f"Reconciliation difference: {money(row.ending_mrr - row.beginning_mrr - row.new_mrr + row.churned_mrr)}"
    )
    left, right = st.columns(2)
    for column, axis in ((left, "plan"), (right, "region")):
        with column, st.container(border=True):
            section(f"MRR by {axis}", f"Closing recurring revenue · {month:%b %Y}")
            frame = data["monthly"]
            frame = frame.loc[frame.month.dt.date.eq(month)]
            if axis == "plan":
                frame = frame.loc[frame.region.eq(region) & ~frame.plan.eq("All")]
                if plan != "All":
                    frame = frame.loc[frame.plan.eq(plan)]
            else:
                frame = frame.loc[frame.plan.eq(plan) & ~frame.region.eq("All")]
                if region != "All":
                    frame = frame.loc[frame.region.eq(region)]
            if frame.empty:
                st.info("No segment values match the current filters.")
            else:
                bars(frame, axis, "ending_mrr", f"revenue-by-{axis}", y_format="$,.0f")
    with st.expander("Financial metric definitions"):
        st.write(
            "MRR is month-close contractual subscription value. ARR annualizes that snapshot. "
            "Cash is the amount actually paid during the reporting month. Failed amounts are unsuccessful charge attempts. "
            "ARPU divides closing MRR by closing subscribers, and payment failure rate divides failed by attempted charges."
        )
    download(monthly, "revenue_monthly", "Download monthly revenue CSV")
