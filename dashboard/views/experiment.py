"""Randomized experiment evidence and a separate prospective calculator."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components.ui import (
    COLORS,
    cards,
    chart,
    count,
    download,
    error_bars,
    percent,
    section,
    setup_error,
    table,
    title,
)
from dashboard.services.data import DataIssue, checked_stage, stage_csv
from dashboard.services.metrics import power_case

LABELS = {
    "activated": "30-day activation",
    "retained_60": "60-day retention",
    "retained_90": "90-day retention",
    "events_30": "30-day events per customer",
    "any_ticket": "Any support ticket",
    "any_failure": "Any failed payment",
}


def calculator():
    section(
        "Power & sample size",
        "Prospective planning for two independent proportions with equal allocation and a two-sided test.",
    )
    with st.container(border=True):
        left, center, right = st.columns(3)
        baseline = left.number_input(
            "Assumed baseline conversion (%)",
            min_value=1.0,
            max_value=99.0,
            value=50.0,
            step=1.0,
        )
        effect = center.number_input(
            "Minimum detectable lift (percentage points)",
            min_value=0.1,
            max_value=90.0,
            value=2.0,
            step=0.1,
        )
        arm = right.number_input(
            "Planned customers per arm",
            min_value=25,
            max_value=1_000_000,
            value=10_000,
            step=250,
        )
        left, right = st.columns(2)
        target = left.slider("Target power (%)", 60, 99, 80)
        alpha = right.select_slider(
            "Significance level", options=[0.01, 0.025, 0.05, 0.10], value=0.05
        )
        if baseline + effect >= 100:
            st.warning(
                "The baseline plus the minimum detectable lift must remain below 100%."
            )
            return
        required, achieved = power_case(
            baseline / 100, effect / 100, arm, target / 100, alpha
        )
        cards(
            ("Required per arm", count(required), f"For {target}% target power"),
            ("Estimated power", percent(achieved, 1), f"At {arm:,} per arm"),
        )
        st.caption(
            "Normal approximation for planning. These inputs do not change the completed experiment."
        )


def render(source, data):
    title(
        "Statistical experimentation",
        "Did improved onboarding cause more customers to activate without material harm?",
        "Randomized intent-to-treat comparison · Synthetic onboarding experiment",
    )
    try:
        meta = checked_stage(source, data, "experiment")
        assets = {
            name: stage_csv(source, "experiment", name)
            for name in (
                "population",
                "effects",
                "balance",
                "subgroups",
                "interactions",
                "guardrails",
                "survival_curve",
                "survival_at_days",
                "business_impact",
            )
        }
    except DataIssue as issue:
        setup_error(issue, "experiment")
        calculator()
        return
    population = assets["population"]
    assigned = population.loc[population.horizon.eq("assigned")].iloc[0]
    effects = assets["effects"].assign(
        label=lambda f: f.outcome.map(LABELS).fillna(f.outcome)
    )
    primary = effects.loc[effects.outcome.eq("activated")].iloc[0]
    cards(
        ("Control assigned", count(assigned.control), "Randomized at acquisition"),
        ("Treatment assigned", count(assigned.treatment), "Randomized at acquisition"),
        (
            "Activation effect",
            f"{primary.effect * 100:+.2f} pp" if pd.notna(primary.effect) else "—",
            "30 days · five or more sessions",
        ),
        (
            "Allocation check",
            f"p = {assigned.p_value:.3f}" if pd.notna(assigned.p_value) else "—",
            "Exact binomial against 50/50",
        ),
    )
    st.write(
        f"**Synthetic product decision:** {meta['decision']}. "
        "The gate uses activation, guardrails, and a prespecified practical margin. Retention economics require separate validation."
    )
    left, right = st.columns(2)
    with left, st.container(border=True):
        section("Outcome comparison")
        selected = st.selectbox(
            "Experiment outcome",
            effects.loc[
                effects.outcome.isin(
                    ["activated", "events_30", "retained_60", "retained_90"]
                ),
                "label",
            ],
        )
        row = effects.loc[effects.label.eq(selected)].iloc[0]
        fig = px.bar(
            x=["Control", "Treatment"],
            y=[row.control, row.treatment],
            color=["Control", "Treatment"],
            color_discrete_sequence=COLORS,
        )
        fig.update_layout(showlegend=False)
        chart(
            fig,
            key="experiment-variant",
            y_format=",.2f" if row.outcome == "events_30" else ".1%",
            zero=True,
            height=240,
        )
        relative = percent(row.relative, 2)
        st.caption(
            f"{str(row.family).title()} outcome · relative effect {relative} · arm counts {count(row.n_control)} / {count(row.n_treatment)}."
        )
    with right, st.container(border=True):
        section(
            "Absolute binary effects",
            "Difference in probability · 95% confidence intervals",
        )
        error_bars(
            effects.loc[
                effects.outcome.isin(LABELS) & ~effects.outcome.eq("events_30")
            ],
            label="label",
            key="experiment-effect",
            height=295,
        )
    with st.expander("Effect estimates, raw p-values, and Holm adjustment"):
        table(
            effects[
                [
                    "label",
                    "family",
                    "effect",
                    "relative",
                    "lower",
                    "upper",
                    "p_value",
                    "holm_p_value",
                ]
            ]
        )
        st.caption(
            "Holm adjustment applies to the three prespecified secondary outcomes. Events are reported in events per customer."
        )
        download(effects, "experiment_effects", "Download experiment effect CSV")
    with st.expander("Randomization diagnostics and guardrails"):
        table(population)
        balance = assets["balance"].assign(
            label=lambda f: f.covariate + " · " + f.level
        )
        fig = px.scatter(
            balance,
            x="smd",
            y="label",
            color="covariate",
            color_discrete_sequence=COLORS,
        )
        fig.add_vline(x=0, line_dash="dot")
        chart(fig, key="experiment-balance", height=480)
        st.caption(
            "Standardized mean differences compare pre-assignment composition. Small imbalances can arise by chance."
        )
        table(
            assets["guardrails"][
                ["outcome", "effect", "lower", "upper", "safety_margin", "bound_used"]
            ]
        )

    section(
        "Exploratory subgroup effects",
        "Activation differences by pre-assignment strata. A subgroup interval alone does not establish heterogeneous effects.",
    )
    group = st.selectbox(
        "Subgroup dimension",
        assets["subgroups"].covariate.unique(),
        key="experiment-subgroup",
    )
    strata = assets["subgroups"].loc[assets["subgroups"].covariate.eq(group)]
    error_bars(
        strata,
        label="level",
        key="experiment-subgroups",
        height=max(260, min(580, 70 + 23 * len(strata))),
    )
    table(
        assets["interactions"].loc[
            assets["interactions"].covariate.eq(group), ["covariate", "p_value"]
        ]
    )

    section(
        "Subscriber survival",
        "Kaplan–Meier estimates with administrative right-censoring. Shading shows pointwise 95% intervals.",
    )
    curves = assets["survival_curve"]
    fig = go.Figure()
    for (variant, series), color, fill in zip(
        curves.groupby("variant"),
        COLORS,
        ["rgba(58,121,181,0.16)", "rgba(22,153,129,0.16)"],
        strict=False,
    ):
        fig.add_scatter(
            x=series.days,
            y=series.lower,
            mode="lines",
            line=dict(width=0, shape="hv"),
            showlegend=False,
            hoverinfo="skip",
        )
        fig.add_scatter(
            x=series.days,
            y=series.upper,
            mode="lines",
            line=dict(width=0, shape="hv"),
            fill="tonexty",
            fillcolor=fill,
            showlegend=False,
            hoverinfo="skip",
        )
        fig.add_scatter(
            x=series.days,
            y=series.survival,
            mode="lines",
            line=dict(shape="hv", color=color, width=2.5),
            name=variant.title(),
            customdata=series.at_risk,
            hovertemplate="Day %{x}<br>Survival %{y:.1%}<br>At risk %{customdata:,}<extra></extra>",
        )
    chart(fig, key="experiment-survival", y_format=".0%", height=310)
    if (p_value := meta["survival"].get("logrank_p_value")) is not None:
        st.caption(f"Exploratory log-rank comparison · p = {p_value:.3f}")
    with st.expander("Numbers at risk and financial assumptions"):
        table(assets["survival_at_days"])
        st.write(
            "The scenario scales the independently estimated retention effect to 10,000 customers, $35 monthly value, and an 80% contribution margin."
        )
        table(assets["business_impact"].round(2))
    calculator()
