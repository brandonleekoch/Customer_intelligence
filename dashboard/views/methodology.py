"""Technical and business methodology, links and limitations."""

import streamlit as st

from dashboard.components.ui import section, title

REPO = "https://github.com/brandonleekoch/Customer_intelligence/blob/main"


def render(source, data):
    title(
        "Methodology & documentation",
        "Trace the path from synthetic subscription records to the business interpretation on each page.",
        "Synthetic data · Python 3.12 · DuckDB · Streamlit · Plotly",
    )
    section("Architecture")
    rows = [
        (
            "Canonical DuckDB",
            "Customers, subscriptions, charges, product events, support tickets, experiment assignments, and churn",
        ),
        (
            "Read-only analytics",
            "Financial rollups, exposure-weighted customer-months, and acquisition cohorts",
        ),
        (
            "Offline analytical artifacts",
            "Randomized experiment estimates, time-split churn metrics and scores, forecasts, and conditional scenario simulations",
        ),
        (
            "Streamlit application",
            "Seven interactive pages, scoped filters, point-in-time lookup, and locally evaluated calculators",
        ),
    ]
    for label, explanation in rows:
        with st.container(border=True):
            st.markdown(f"**{label}**")
            st.write(explanation)
    section("How the results were produced")
    left, right = st.columns(2)
    with left:
        st.markdown(f"""
**Synthetic data and SQL.** The seeded generator emits related subscription SaaS records. Canonical validation catches duplicates, invalid timestamps and broken relationships. DuckDB aggregates large event history before data reaches the browser. [Data dictionary]({REPO}/docs/data_dictionary.md) · [Metric definitions]({REPO}/docs/metric_definitions.md)

**Randomized experimentation.** Customer-level onboarding allocation, intent-to-treat outcomes, complete fixed-horizon follow-up, Holm-adjusted secondary tests, and right-censored survival. [Experiment design]({REPO}/docs/experiment_design.md) · [Experiment report]({REPO}/reports/experiment_analysis.md)

**Point-in-time machine learning.** Features use data before cutoff. Chronological training, calibration, validation, and final test stay separate. [Modeling methodology]({REPO}/docs/modeling_methodology.md) · [Model card]({REPO}/docs/model_card.md)
""")
    with right:
        st.markdown(f"""
**Explanations and behavioral segments.** Permutation assesses the selected model. Customer-level logistic terms and XGBoost benchmark SHAP describe different predictors. Behavioral K-means fits without churn labels. [Machine learning report]({REPO}/reports/machine_learning_analysis.md)

**Forecasts and scenarios.** Expanding-window backtests compare fixed specifications on comparable origins. Plan-level scenarios reconcile subscribers, MRR and cash. Conditional Monte Carlo expresses variation under stated assumptions. [Forecasting methodology]({REPO}/docs/forecasting_methodology.md) · [Forecasting report]({REPO}/reports/revenue_forecasting_analysis.md)

**Reproduction.** Locked dependencies and local commands reproduce canonical data, statistical estimates, model outputs and forecasts. [Dashboard guide]({REPO}/docs/dashboard_guide.md) · [Notebook index]({REPO}/README.md)
""")
    section("Interpretation limits")
    st.write(
        "Data and customer identifiers are synthetic. The onboarding result describes the simulated experiment. "
        "Churn predictions are modest, predictive feature contributions are associative, and no follow-on intervention was evaluated. "
        "Only 24 default report months constrain longer-horizon forecasting evidence. Scenario outputs depend on input assumptions."
    )
    st.caption(
        "Demo mode packages computed aggregates. Full mode reads a local canonical snapshot and matching prepared artifacts."
    )
