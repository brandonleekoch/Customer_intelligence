"""Executive landing page with snapshot-specific performance and outlook."""

import pandas as pd
import streamlit as st

from dashboard.components.ui import (
    cards,
    count,
    money,
    percent,
    section,
    setup_error,
    title,
    trend,
)
from dashboard.services.data import DataIssue, checked_stage, stage_csv


def render(source, data):
    all_months = data["monthly"].query("plan == 'All' and region == 'All'")
    dates = all_months.month.dt.date.tolist()
    title(
        "Executive overview",
        "Track customer growth, recurring revenue and the decisions that shape the next month.",
        f"Observed reporting window · {dates[0]:%b %Y} – {dates[-1]:%b %Y}",
    )
    report = st.selectbox(
        "Reporting month",
        dates,
        index=len(dates) - 1,
        format_func=lambda day: day.strftime("%B %Y"),
        key="exec-month",
    )
    scope = all_months.loc[all_months.month.le(pd.Timestamp(report))]
    last = scope.iloc[-1]
    risk_value, risk_note, risk_issue = "—", "Latest cutoff only", None
    if report == dates[-1]:
        try:
            risk = checked_stage(source, data, "model")["current"]
            risk_value = money(risk["expected_mrr_exposure"])
            risk_note = f"Risk cutoff · {risk['cutoff']}"
        except DataIssue as issue:
            risk_note = "Model artifact unavailable"
            risk_issue = issue
    cards(
        ("Total acquired", count(last.cumulative_acquired), "Through report close"),
        ("Active subscribers", count(last.active_subscribers), "At report close"),
        ("Monthly recurring revenue", money(last.ending_mrr), "Contracted at close"),
        ("Annualized recurring revenue", money(last.arr), "12 × closing MRR"),
        ("Cash collections", money(last.cash_collections), "Paid charges this month"),
        ("Customer churn", percent(last.churn_rate, 2), "Opening subscriber cohort"),
        ("Monthly active users", count(last.mau), "Customers with product activity"),
        ("Expected next-month MRR exposure", risk_value, risk_note),
    )
    if risk_issue:
        with st.expander("Set up current risk exposure"):
            setup_error(risk_issue, "model")

    left, right = st.columns([1.45, 1])
    with left, st.container(border=True):
        section(
            "Recurring revenue & cash",
            "Contract value at close and cash received during each month.",
        )
        trend(scope, ["ending_mrr", "cash_collections"], "exec-revenue")
    with right, st.container(border=True):
        section("Customer movement", "New subscriptions and cancellations by month.")
        trend(scope, ["acquisitions", "cancellations"], "exec-movement")

    left, right = st.columns([1.45, 1])
    with left, st.container(border=True):
        section(
            "Opening-cohort retention",
            "Opening subscribers still active immediately after month close.",
        )
        trend(scope, ["retention_rate"], "exec-retention", height=240)
    with right, st.container(border=True):
        section("Revenue outlook", "Statistical forecast from the latest issuance.")
        try:
            meta = checked_stage(source, data, "forecast")
            fc = stage_csv(source, "forecast", "forward_forecasts")
            forecast = fc.loc[fc.status.eq("ok")].pivot(
                index="target_month", columns="target", values="prediction"
            )
            if not forecast.empty and {"ending_mrr", "cash_collections"}.issubset(
                forecast
            ):
                st.caption(
                    f"Issued {meta['issuance']} · {meta['selected_models']['ending_mrr']}"
                )
                trend(
                    forecast.reset_index(),
                    ["ending_mrr", "cash_collections"],
                    "exec-outlook",
                    x="target_month",
                    height=204,
                )
            else:
                st.info("Forward forecasts are unavailable for the selected snapshot.")
        except DataIssue as issue:
            setup_error(issue, "forecast")
    section("Executive findings")
    total = scope.cash_collections.sum()
    peak = scope.loc[scope.ending_mrr.idxmax()]
    st.write(
        f"Cash collected through **{report:%B %Y}** totaled **{money(total)}**. "
        f"Closing MRR reached a high of **{money(peak.ending_mrr)}** in **{peak.month:%B %Y}** "
        "within this reporting window."
    )
    try:
        summary = checked_stage(source, data, "experiment")
        effects = stage_csv(source, "experiment", "effects")
        activation = effects.loc[effects.outcome.eq("activated")]
        if (
            not activation.empty
            and activation.iloc[0][["effect", "lower", "upper"]].notna().all()
        ):
            row = activation.iloc[0]
            st.write(
                f"The completed onboarding experiment estimated **{row.effect * 100:+.2f} pp** in 30-day "
                f"activation (95% CI {row.lower * 100:+.2f} to {row.upper * 100:+.2f} pp). "
                f"Synthetic decision: **{summary['decision']}**."
            )
    except DataIssue as issue:
        setup_error(issue, "experiment")
