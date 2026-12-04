"""Financial forecasts, backtests and hypothetical plan-level scenarios."""

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from customer_intelligence.forecasting.drivers import read_scenarios
from dashboard.components.ui import (
    BLUE,
    COLORS,
    ORANGE,
    TEAL,
    bars,
    cards,
    chart,
    count,
    download,
    money,
    percent,
    section,
    setup_error,
    table,
    title,
)
from dashboard.services.data import DataIssue, checked_stage, stage_csv
from dashboard.services.metrics import scenario_case

TARGETS = {"Ending MRR": "ending_mrr", "Cash collections": "cash_collections"}
DEFAULTS = {
    "acquisitions": int(read_scenarios()["base"].acquisitions),
    "churn": 4.8,
    "failure": 5.0,
    "basic": 60,
    "pro": 32,
    "horizon": 12,
    "target": 625_000,
}
CASE_COLORS = {"downside": ORANGE, "base": BLUE, "upside": TEAL}


def reset_case():
    for field in DEFAULTS:
        st.session_state.pop(f"scenario-{field}", None)
    st.session_state.pop("scenario-applied", None)


def forecast_plot(observed, forecast, target, level, key):
    fig = go.Figure()
    fig.add_scatter(
        x=observed.month,
        y=observed[target],
        name="Observed",
        mode="lines+markers",
        line=dict(color=BLUE, width=2.5),
    )
    forward = forecast.loc[forecast.target.eq(target) & forecast.status.eq("ok")]
    if not forward.empty:
        fig.add_scatter(
            x=forward.target_month,
            y=forward[f"lower_{level}"],
            mode="lines",
            line=dict(width=0),
            showlegend=False,
            hoverinfo="skip",
        )
        fig.add_scatter(
            x=forward.target_month,
            y=forward[f"upper_{level}"],
            mode="lines",
            fill="tonexty",
            fillcolor="rgba(22,153,129,0.20)",
            line=dict(width=0),
            name=f"Approx. {level}% interval",
        )
        fig.add_scatter(
            x=forward.target_month,
            y=forward.prediction,
            name="Statistical forecast",
            mode="lines+markers",
            line=dict(color=TEAL, dash="dash", width=2.5),
        )
    chart(fig, key=key, y_format="$,.0f", height=335)


def calculator(data):
    section(
        "Financial scenario calculator",
        "Hypothetical projections from the observed plan book. Reset restores the portfolio’s base assumptions.",
    )
    st.button("Reset to defaults", on_click=reset_case, key="scenario-reset")
    with st.form("scenario-form", border=True):
        left, center, right = st.columns(3)
        acquisitions = left.number_input(
            "Monthly acquisitions",
            min_value=0,
            max_value=25_000,
            value=DEFAULTS["acquisitions"],
            step=25,
            key="scenario-acquisitions",
        )
        churn = center.number_input(
            "Monthly churn (%)",
            min_value=0.0,
            max_value=100.0,
            value=DEFAULTS["churn"],
            step=0.1,
            key="scenario-churn",
        )
        failure = right.number_input(
            "Payment failure (%)",
            min_value=0.0,
            max_value=100.0,
            value=DEFAULTS["failure"],
            step=0.1,
            key="scenario-failure",
        )
        left, center, right = st.columns(3)
        basic = left.number_input(
            "Basic plan mix (%)", 0, 100, DEFAULTS["basic"], key="scenario-basic"
        )
        pro = center.number_input(
            "Pro plan mix (%)", 0, 100, DEFAULTS["pro"], key="scenario-pro"
        )
        horizon = right.selectbox(
            "Projection months", [3, 6, 12], index=2, key="scenario-horizon"
        )
        target = st.number_input(
            "Hypothetical ending MRR target (USD)",
            min_value=0,
            max_value=100_000_000,
            value=DEFAULTS["target"],
            step=25_000,
            key="scenario-target",
        )
        st.caption(
            "Team receives the remaining plan mix. Cancellations come from opening subscribers only."
        )
        apply = st.form_submit_button("Recalculate scenario", type="primary")
    if apply:
        st.session_state["scenario-applied"] = (
            acquisitions,
            churn,
            failure,
            basic,
            pro,
            horizon,
            target,
        )
    case = st.session_state.get("scenario-applied", tuple(DEFAULTS.values()))
    new, churn, failure, basic, pro, horizon, target = case
    try:
        projection = scenario_case(
            data["plans"], new, churn / 100, failure / 100, basic, pro, horizon
        )
    except ValueError as issue:
        st.warning(str(issue))
        return
    end = projection.iloc[-1]
    st.caption(
        f"Applied · {new:,} acquisitions/month · {churn:.1f}% churn · {failure:.1f}% failures · "
        f"Basic/Pro/Team {basic}% / {pro}% / {100 - basic - pro}%"
    )
    cards(
        ("Closing subscribers", count(end.closing_subscribers), f"Month {horizon}"),
        (
            "Ending MRR",
            money(end.ending_mrr),
            f"Gap vs target {money(end.ending_mrr - target)}",
        ),
        ("Annualized run rate", money(end.arr), "12 × ending MRR"),
        ("Cumulative cash", money(end.cumulative_cash), f"Months 1–{horizon}"),
    )
    fig = go.Figure()
    fig.add_scatter(
        x=projection.month,
        y=projection.ending_mrr,
        name="Hypothetical ending MRR",
        mode="lines+markers",
        line=dict(color=TEAL, width=2.5),
    )
    fig.add_scatter(
        x=projection.month,
        y=projection.cash_collections,
        name="Hypothetical monthly cash",
        mode="lines+markers",
        line=dict(color=BLUE, width=2.0),
    )
    fig.add_hline(y=target, line_dash="dot", line_color=ORANGE)
    chart(fig, key="scenario-custom", y_format="$,.0f", height=300)
    difference = (
        (
            projection.opening_mrr
            + projection.new_mrr
            - projection.churned_mrr
            - projection.ending_mrr
        )
        .abs()
        .max()
    )
    count_difference = (
        (
            projection.opening_subscribers
            + projection.acquisitions
            - projection.cancellations
            - projection.closing_subscribers
        )
        .abs()
        .max()
    )
    st.caption(
        f"Maximum reconciliation differences: {money(difference)} MRR · {count(count_difference)} subscribers."
    )
    table(
        projection[
            [
                "horizon",
                "closing_subscribers",
                "acquisitions",
                "cancellations",
                "opening_mrr",
                "new_mrr",
                "churned_mrr",
                "ending_mrr",
                "cash_collections",
                "arr",
            ]
        ].round(2)
    )
    download(
        projection,
        "hypothetical_financial_projection",
        "Download hypothetical projection CSV",
    )


def render(source, data):
    title(
        "Forecasting & financial planning",
        "Explore observed revenue, compare temporal forecasts, and test a reconciled financial plan.",
        "Observed history · Statistical forecasts · Hypothetical scenarios",
    )
    try:
        meta = checked_stage(source, data, "forecast")
        assets = {
            name: stage_csv(source, "forecast", name)
            for name in (
                "forward_forecasts",
                "forecast_metrics",
                "scenario_projections",
                "simulation_summary",
                "sensitivity",
                "backtest_predictions",
                "model_selection",
            )
        }
    except DataIssue as issue:
        setup_error(issue, "forecast")
        calculator(data)
        return

    summary = assets["forward_forecasts"]
    latest = data["history"].iloc[-1]
    ahead = summary.loc[summary.horizon.eq(1)].set_index("target")
    cards(
        ("Observed ending MRR", money(latest.ending_mrr), f"{latest.month:%b %Y}"),
        (
            "Observed monthly cash",
            money(latest.cash_collections),
            "Actually paid at last close",
        ),
        (
            "Next-month MRR forecast",
            money(ahead.loc["ending_mrr", "prediction"]),
            meta["selected_models"]["ending_mrr"],
        ),
        (
            "Next-month cash forecast",
            money(ahead.loc["cash_collections", "prediction"]),
            f"Issued {meta['issuance']}",
        ),
    )
    section(
        "Observed and forecast revenue",
        f"Issued {meta['issuance']}. Intervals use errors observable at issuance.",
    )
    left, right = st.columns(2)
    target_label = left.selectbox("Forecast target", list(TARGETS))
    level = right.selectbox(
        "Prediction interval", [80, 95], index=1, format_func=lambda value: f"{value}%"
    )
    target = TARGETS[target_label]
    forecast_plot(data["history"], summary, target, level, "forecast-outlook")
    if summary.loc[summary.target.eq(target), f"lower_{level}"].isna().any():
        st.caption(
            "Some horizons have too few comparable errors for a prediction interval."
        )
    with st.expander("Forecast values by target month"):
        table(
            summary.loc[
                summary.target.eq(target),
                [
                    "target_month",
                    "horizon",
                    "model",
                    "prediction",
                    "lower_80",
                    "upper_80",
                    "lower_95",
                    "upper_95",
                    "interval_errors",
                ],
            ].round(2)
        )
        download(summary, "statistical_forecast", "Download forecast CSV")

    section(
        "Rolling-origin backtest",
        "Model selection uses one-month validation MAE. Holdout comparisons retain the original selection.",
    )
    left, right = st.columns(2)
    period = left.radio("Backtest period", ["Holdout", "Validation"], horizontal=True)
    horizons = assets["forecast_metrics"].horizon.dropna().astype(int).unique().tolist()
    if horizons:
        horizon = right.selectbox(
            "Forecast horizon",
            sorted(horizons),
            format_func=lambda h: f"{h} month{'s' if h != 1 else ''}",
        )
        metrics = (
            assets["forecast_metrics"]
            .loc[
                assets["forecast_metrics"].block.eq(period.lower())
                & assets["forecast_metrics"].target.eq(target)
                & assets["forecast_metrics"].horizon.eq(horizon)
            ]
            .sort_values("mae")
        )
        if metrics.empty:
            st.info("No comparable origins are available for this evaluation slice.")
        else:
            bars(
                metrics,
                "mae",
                "model",
                "forecast-model-errors",
                horizontal=True,
                height=320,
            )
            table(
                metrics[
                    [
                        "model",
                        "selected",
                        "origins",
                        "mae",
                        "rmse",
                        "wape",
                        "bias",
                        "coverage_95",
                        "interval_origins_95",
                    ]
                ].round(4)
            )
        candidates = assets["backtest_predictions"]
        actual = candidates.loc[
            candidates.block.eq(period.lower())
            & candidates.target.eq(target)
            & candidates.horizon.eq(horizon)
            & candidates.model.eq(meta["selected_models"][target])
            & candidates.status.eq("ok")
        ]
        if not actual.empty:
            fig = px.line(
                actual.melt(
                    id_vars="target_month", value_vars=["actual", "prediction"]
                ),
                x="target_month",
                y="value",
                color="variable",
                markers=True,
                color_discrete_sequence=COLORS,
            )
            chart(fig, key="forecast-rolling-model", y_format="$,.0f", height=260)
    else:
        st.info("This short snapshot has no comparable evaluation origins.")
    with st.expander("Candidate availability"):
        table(assets["model_selection"])
        st.caption(
            "Some low-order ARIMA fits did not converge. Six-month holdout evidence has very few origins."
        )

    section(
        "Financial planning cases",
        "Driver-based projections use different acquisition, churn, plan mix, and collection assumptions.",
    )
    cases = assets["scenario_projections"]
    fig = px.line(
        cases,
        x="month",
        y=target,
        color="scenario",
        markers=True,
        color_discrete_map=CASE_COLORS,
    )
    chart(fig, key="forecast-scenarios", y_format="$,.0f", height=330)
    with st.expander("Scenario landmarks and sensitivity"):
        table(
            cases.loc[
                cases.horizon.isin([3, 6, 12]),
                [
                    "scenario",
                    "horizon",
                    "closing_subscribers",
                    "ending_mrr",
                    "cash_collections",
                    "cumulative_cash",
                ],
            ].round(2)
        )
        table(assets["sensitivity"].round(2))
        download(cases, "preset_financial_scenarios", "Download preset scenario CSV")
    section(
        "Conditional Monte Carlo",
        "These stored distributions condition on the selected scenario assumptions.",
    )
    distribution = assets["simulation_summary"]
    case = st.selectbox(
        "Simulation case", ["base", "downside", "upside"], format_func=str.title
    )
    samples = distribution.loc[
        distribution.scenario.eq(case) & distribution.metric.eq(target)
    ]
    fig = go.Figure()
    fig.add_scatter(
        x=samples.month,
        y=samples.p10,
        line=dict(width=0),
        showlegend=False,
        hoverinfo="skip",
    )
    fig.add_scatter(
        x=samples.month,
        y=samples.p90,
        fill="tonexty",
        fillcolor="rgba(58,121,181,0.22)",
        name="P10–P90 conditional range",
        line=dict(width=0),
    )
    fig.add_scatter(
        x=samples.month,
        y=samples["median"],
        mode="lines+markers",
        line=dict(color=BLUE),
        name="Median",
    )
    chart(fig, key="forecast-monte-carlo", y_format="$,.0f", height=300)
    risks = distribution.loc[
        distribution.scenario.eq(case)
        & distribution.metric.eq("ending_mrr")
        & distribution.hypothetical_target.notna()
    ]
    if not risks.empty:
        table(
            risks[
                ["horizon", "hypothetical_target", "probability_below_target"]
            ].assign(
                probability_below_target=lambda f: f.probability_below_target.map(
                    lambda v: percent(v, 2)
                )
            )
        )
    calculator(data)
