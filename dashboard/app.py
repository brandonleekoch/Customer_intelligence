"""Streamlit entry point for Customer Intelligence."""

import sys
from pathlib import Path

import streamlit as st

# Streamlit adds the script directory rather than the repository package root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dashboard.components.ui import title
from dashboard.services.data import (
    DATASET_COMMAND,
    ROOT,
    DataIssue,
    Source,
    history,
    preferred_source,
)
from dashboard.views import (
    customers,
    experiment,
    forecast,
    machine,
    methodology,
    overview,
    revenue,
)

PAGES = {
    "Executive overview": overview.render,
    "Customer analytics": customers.render,
    "Revenue intelligence": revenue.render,
    "Statistical experimentation": experiment.render,
    "Machine learning": machine.render,
    "Forecasting & planning": forecast.render,
    "Methodology": methodology.render,
}


def run() -> None:
    st.set_page_config(
        page_title="Customer Intelligence",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.html((ROOT / "dashboard/styles/app.css").read_text())
    source = preferred_source()
    with st.sidebar:
        st.html(
            '<div class="ci-brand"><div class="ci-brand-mark">CI</div><div class="ci-brand-name">Customer Intelligence</div></div>'
        )
        st.caption("Synthetic subscription SaaS")
        page = st.radio(
            "Navigation", list(PAGES), label_visibility="collapsed", key="nav"
        )
        st.divider()
        modes = ["Full local", "Portfolio demo"]
        mode = st.selectbox(
            "Data source", modes, index=int(source.is_demo), key="data-mode"
        )
        source = Source(
            "demo" if mode == "Portfolio demo" else "full", source.data, source.reports
        )
        st.caption(
            "Tracked aggregates · customer lookup unavailable"
            if source.is_demo
            else "Read-only canonical snapshot and local artifacts"
        )
    if page == "Methodology":
        PAGES[page](source, {})
        return
    try:
        with st.spinner("Preparing monthly analytical aggregates…"):
            data = history(source)
    except DataIssue as issue:
        title(page, "The dashboard needs a verified synthetic snapshot.")
        st.warning(str(issue))
        if not source.is_demo:
            st.code(DATASET_COMMAND, language="bash")
            st.info(
                "Select Portfolio demo in the sidebar to explore the tracked aggregate snapshot."
            )
        else:
            st.info("Restore the tracked demo snapshot from the repository.")
        return
    if source.is_demo:
        st.info(
            "Portfolio demo · computed aggregates from the reference run. Individual customer records are unavailable."
        )
    PAGES[page](source, data)
    st.html(
        '<div class="ci-foot">Customer Intelligence · Synthetic data portfolio</div>'
    )


run()
