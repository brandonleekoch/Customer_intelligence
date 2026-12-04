"""Model evaluation, explanations, synthetic customer lookup and outreach sensitivity."""

import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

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
from dashboard.services.data import (
    DataIssue,
    checked_stage,
    stage_csv,
    stage_json,
    version_of,
)
from dashboard.services.metrics import outreach_case
from dashboard.services.risk import contributions, customer, ranked_exposure, score_path


def explorer(source, metadata, stats):
    section(
        "Synthetic customer explorer",
        f"Current scoring cutoff {stats['cutoff']} · next calendar month.",
    )
    if source.is_demo:
        st.info(
            "Aggregate demo mode includes model and segment summaries. Individual customer lookup requires full local scores."
        )
        return None
    try:
        path = score_path(source, stats)
    except DataIssue as issue:
        setup_error(issue, "model")
        return None
    identifier = st.number_input(
        "Synthetic customer ID",
        min_value=1,
        value=None,
        step=1,
        placeholder="Enter a customer identifier",
    )
    if identifier is None:
        st.caption(
            "Enter an identifier from the generated synthetic customer population."
        )
        return path
    features = path.parent / "features/current.parquet"
    try:
        row = customer(
            path, features, identifier, (version_of(path), version_of(features))
        )
    except (OSError, duckdb.Error):
        st.warning("Customer detail artifacts are unavailable or incompatible.")
        return path
    if row is None:
        st.info("This customer has no active account score at the current cutoff.")
        return path
    cards(
        (
            "Next-month churn probability",
            percent(row["probability"], 2),
            f"Synthetic ID {identifier}",
        ),
        (
            "Subscription price",
            money(row["monthly_price"]),
            f"{row['plan'].title()} · {row['region']}",
        ),
        (
            "Expected MRR exposure",
            money(row["mrr_exposure"]),
            "Probability × contract price",
        ),
        (
            "Behavioral segment",
            f"Segment {int(row['segment'])}",
            "Current behavioral clustering",
        ),
    )
    traits = {
        "tenure_days": "Tenure (days)",
        "events_1m": "Prior-month events",
        "failures_1m": "Prior-month failed payments",
        "tickets_1m": "Prior-month support tickets",
        "experiment_variant": "Onboarding assignment",
    }
    details = {label: row[field] for field, label in traits.items() if field in row}
    if details:
        table(
            pd.DataFrame(
                {
                    "Customer characteristic": list(details),
                    "Value": [str(v) for v in details.values()],
                }
            )
        )
    local = path.parent / "local_contributions.parquet"
    if metadata["selected_model"] == "Logistic Regression" and version_of(local):
        try:
            explained = contributions(
                local, identifier, row["cutoff"], row["probability"], version_of(local)
            )
        except (OSError, duckdb.Error):
            explained = pd.DataFrame()
        if not explained.empty:
            section(
                "Selected Logistic Regression · customer contributions",
                "Encoded terms contribute to raw log-odds. Sigmoid calibration is applied afterward.",
            )
            explained["feature"] = explained.feature.str.replace(
                "num__", "", regex=False
            ).str.replace("cat__", "", regex=False)
            fig = px.bar(
                explained,
                y="feature",
                x="log_odds_contribution",
                orientation="h",
                color=explained.log_odds_contribution.ge(0).map(
                    {True: "Higher raw risk", False: "Lower raw risk"}
                ),
                color_discrete_map={"Higher raw risk": ORANGE, "Lower raw risk": BLUE},
            )
            fig.update_yaxes(autorange="reversed")
            chart(fig, key="risk-local", height=285, x_format=".3f")
            st.caption(
                f"Raw probability {percent(explained.raw_probability.iloc[0], 2)} · displayed calibrated probability {percent(row['probability'], 2)}."
            )
            return path
    st.caption(
        "A matching local contribution file is unavailable for this score. The XGBoost explanation below describes a separate benchmark."
    )
    return path


def outreach(source, data, summary, path):
    section(
        "Outreach sensitivity",
        "Hypothetical contact cost and incremental preventability. This tool does not initiate outreach.",
    )
    with st.container(border=True):
        left, middle, right = st.columns(3)
        if source.is_demo:
            capacity = left.select_slider("Capacity (%)", options=[5, 10, 20], value=10)
        else:
            capacity = left.slider("Capacity (%)", 1, 25, 10)
        cost = middle.number_input(
            "Cost per contact (USD)",
            min_value=0.0,
            max_value=100.0,
            value=1.0,
            step=0.25,
        )
        effectiveness = right.slider("Assumed preventability (%)", 0, 100, 20)
        if source.is_demo:
            scenario = stage_csv(source, "model", "outreach_scenarios")
            matched = scenario.loc[np.isclose(scenario.capacity, capacity / 100)]
            if matched.empty:
                st.info("This capacity has no tracked aggregate result.")
                return
            group = matched.iloc[0]
            contacts, exposure = int(group.contacts), float(group.selected_exposure)
        elif path is not None:
            try:
                contacts, exposure = ranked_exposure(
                    path, int(summary["customers"] * capacity / 100), version_of(path)
                )
            except (OSError, duckdb.Error):
                st.warning("The ranked score artifact could not be queried.")
                return
        else:
            st.info(
                "Regenerate the scored population to calculate top-capacity outreach in full mode."
            )
            return
        preserved, net = outreach_case(exposure, contacts, cost, effectiveness / 100)
        cards(
            ("Contacts at capacity", count(contacts), "Highest predicted churn scores"),
            ("Ranked expected exposure", money(exposure), "Before intervention"),
            (
                "Hypothetical MRR preserved",
                money(preserved),
                "Exposure × assumed effect",
            ),
            ("Hypothetical one-month net", money(net), "After contact costs"),
        )


def render(source, data):
    title(
        "Machine learning & customer intelligence",
        "Review model performance, explore synthetic customer risk, and compare behavioral segments.",
        "Predictive results · Original temporal evaluation",
    )
    try:
        checked = checked_stage(source, data, "model")
        assets = {
            name: stage_csv(source, "model", name)
            for name in (
                "model_metrics",
                "splits",
                "test_operating_metrics",
                "test_reliability",
                "test_top_k",
                "permutation",
                "shap_global",
                "segment_profiles",
                "test_intervals",
                "current_risk_hist",
                "logistic_coefficients",
                "outreach_scenarios",
            )
        }
    except DataIssue as issue:
        setup_error(issue, "model")
        return
    meta, summary = checked["model"], checked["current"]
    model = meta["selected_model"]
    results = assets["model_metrics"]
    test = results.loc[results.model.eq(model) & results.split.eq("test")].iloc[0]
    cards(
        ("Selected model", model, f"{meta['calibration'].title()} calibration"),
        (
            "Test ROC-AUC",
            f"{test.roc_auc:.3f}" if pd.notna(test.roc_auc) else "—",
            "Discrimination",
        ),
        (
            "Average precision",
            percent(test.average_precision, 2),
            f"Test prevalence {percent(test.prevalence, 2)}",
        ),
        (
            "Expected MRR exposure",
            money(summary["expected_mrr_exposure"]),
            f"Scored {summary['cutoff']}",
        ),
    )
    st.caption(
        "Discrimination is modest. These are synthetic probabilities for monitoring and analysis; actual preventability requires randomized evidence."
    )
    with st.expander("Temporal design and cohort counts"):
        table(assets["splits"])
        table(assets["test_intervals"])

    section(
        "Model comparison",
        "Use validation for model selection; the final test remains separate.",
    )
    evaluation = st.radio("Evaluation period", ["Test", "Validation"], horizontal=True)
    comparison = results.loc[results.split.eq(evaluation.lower())]
    fig = px.bar(
        comparison,
        x="model",
        y="average_precision",
        color="model",
        color_discrete_sequence=COLORS,
        hover_data=["roc_auc", "brier", "log_loss", "precision", "recall"],
    )
    fig.update_layout(showlegend=False)
    fig.add_hline(
        y=float(comparison.prevalence.iloc[0]), line_dash="dot", line_color=ORANGE
    )
    chart(fig, key="ml-comparison", y_format=".1%", height=275, zero=True)
    with st.expander("Model metrics"):
        table(
            comparison[
                [
                    "model",
                    "calibration",
                    "rows",
                    "roc_auc",
                    "average_precision",
                    "precision",
                    "recall",
                    "brier",
                    "log_loss",
                ]
            ]
        )
        download(comparison, "model_metrics", "Download model metrics CSV")
    left, right = st.columns(2)
    with left, st.container(border=True):
        section(
            "Probability calibration",
            "Observed test frequency versus mean model score.",
        )
        bins = assets["test_reliability"].loc[
            assets["test_reliability"].model.eq(model)
        ]
        fig = px.line(
            bins,
            x="mean_score",
            y="observed",
            color="method",
            markers=True,
            color_discrete_sequence=COLORS,
            hover_data=["n"],
        )
        if not bins.empty:
            upper = max(0.10, bins[["mean_score", "observed"]].to_numpy().max())
            fig.add_scatter(
                x=[0, upper],
                y=[0, upper],
                mode="lines",
                line=dict(dash="dot", color=ORANGE),
                name="Ideal calibration",
            )
        chart(fig, key="ml-calibration", x_format=".0%", y_format=".0%", height=275)
    with right, st.container(border=True):
        section("Confusion matrix")
        policy = st.radio(
            "Decision rule",
            ["Highest-risk 10%", "Locked outreach policy"],
            horizontal=True,
        )
        row = (
            test
            if policy == "Highest-risk 10%"
            else assets["test_operating_metrics"].iloc[0]
        )
        z = [[row.tn, row.fp], [row.fn, row.tp]]
        fig = go.Figure(
            go.Heatmap(
                z=z,
                x=["No outreach", "Outreach"],
                y=["Stayed", "Canceled"],
                colorscale="Teal",
                text=[[f"{v:,.0f}" for v in values] for values in z],
                texttemplate="%{text}",
                showscale=False,
                hovertemplate="%{y} · %{x}: %{text}<extra></extra>",
            )
        )
        chart(fig, key="ml-confusion", height=232)
        st.caption(
            f"Precision {percent(row.precision, 2)} · recall {percent(row.recall, 2)}."
        )
    section("Gains & lift")
    top = assets["test_top_k"]
    curve = st.radio(
        "Ranking view",
        ["Cumulative gains", "Lift", "Precision at capacity"],
        horizontal=True,
    )
    fields = {
        "Cumulative gains": "recall_at_k",
        "Lift": "lift",
        "Precision at capacity": "precision_at_k",
    }
    fig = px.line(
        top,
        x="capacity",
        y=fields[curve],
        markers=True,
        color_discrete_sequence=[TEAL],
        hover_data=["selected", "churns_reached"],
    )
    if curve == "Cumulative gains":
        fig.add_scatter(
            x=[0, 1],
            y=[0, 1],
            mode="lines",
            line=dict(dash="dot", color=ORANGE),
            name="Random ranking",
        )
    chart(
        fig,
        key="ml-gains",
        x_format=".0%",
        y_format=".2f" if curve == "Lift" else ".0%",
        height=270,
    )

    path = explorer(source, meta, summary)
    outreach(source, data, summary, path)
    section(
        "Behavioral segments",
        "K-means was fitted on current behavior. Risk and price were joined after fitting.",
    )
    segments = assets["segment_profiles"].assign(
        label=lambda f: "Segment " + f.segment.astype(str)
    )
    table(
        segments[
            [
                "label",
                "customers",
                "event_rate",
                "failure_rate_history",
                "ticket_rate",
                "mean_risk",
                "expected_mrr_exposure",
            ]
        ].round(4)
    )
    if not source.is_demo:
        try:
            pca = stage_csv(source, "model", "cluster_pca")
            pca["segment"] = "Segment " + pca.segment.astype(str)
            fig = px.scatter(
                pca,
                x="pc1",
                y="pc2",
                color="segment",
                color_discrete_sequence=COLORS,
                opacity=0.7,
            )
            chart(fig, key="ml-cluster-pca", height=300)
        except DataIssue as issue:
            st.caption(str(issue))
    bars(
        segments,
        "label",
        "expected_mrr_exposure",
        "ml-segment-exposure",
        y_format="$,.0f",
    )
    with st.expander("Risk distribution and segment methodology"):
        histogram = assets["current_risk_hist"]
        fig = go.Figure(
            go.Bar(
                x=(histogram.left + histogram.right) / 2,
                y=histogram.customers,
                width=histogram.right - histogram.left,
                marker_color=BLUE,
            )
        )
        chart(fig, key="ml-risk-hist", x_format=".0%", height=250)
        try:
            st.write(
                "Cluster inputs: "
                + ", ".join(stage_json(source, "model", "segment_metadata")["features"])
            )
        except DataIssue as issue:
            st.caption(str(issue))
    left, right = st.columns(2)
    with left:
        section(
            f"{model} · permutation importance",
            "Validation average-precision decline after shuffling each feature or feature group.",
        )
        bars(
            assets["permutation"].head(10).iloc[::-1],
            "mean_ap_decrease",
            "feature",
            "ml-permutation",
            horizontal=True,
        )
    with right:
        section(
            "XGBoost benchmark · SHAP",
            "Separate tree model. Mean absolute contribution to raw log-odds.",
        )
        bars(
            assets["shap_global"].head(10).iloc[::-1],
            "mean_abs_log_odds",
            "feature",
            "ml-shap",
            horizontal=True,
        )
    if not source.is_demo:
        with st.expander("XGBoost benchmark SHAP distribution"):
            try:
                shap = stage_csv(source, "model", "shap_beeswarm")
                fig = px.box(
                    shap,
                    x="shap_value",
                    y="feature",
                    color_discrete_sequence=[TEAL],
                    points=False,
                )
                chart(fig, key="ml-shap-distribution", height=340, x_format=".2f")
            except DataIssue as issue:
                st.caption(str(issue))
    with st.expander("Logistic coefficient estimates"):
        st.write(
            "Coefficients describe the raw logistic score for an encoded feature. They are predictive associations."
        )
        table(assets["logistic_coefficients"])
