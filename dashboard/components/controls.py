"""Page-scoped reporting filters."""

import streamlit as st

from dashboard.services.data import TENURE_BANDS


def history_filters(data, prefix: str, *, tenure: bool = False):
    """Select complete report months and disjoint dimensions on the current page."""
    months = data["history"].month.dt.date.tolist()
    with st.container(border=True):
        columns = st.columns([2, 1, 1, 1] if tenure else [2, 1, 1])
        with columns[0]:
            if len(months) > 1:
                labels = {month.strftime("%b %Y"): month for month in months}
                options = list(labels)
                start, end = st.select_slider(
                    "Reporting months",
                    options,
                    value=(options[0], options[-1]),
                    key=f"{prefix}-window",
                )
                window = labels[start], labels[end]
            else:
                st.caption(months[0].strftime("Reporting month · %B %Y"))
                window = months[0], months[0]
        with columns[1]:
            plans = sorted(set(data["monthly"].plan) - {"All"})
            plan = st.selectbox(
                "Subscription plan", ["All", *plans], key=f"{prefix}-plan"
            )
        with columns[2]:
            regions = sorted(set(data["monthly"].region) - {"All"})
            region = st.selectbox(
                "Geographic region", ["All", *regions], key=f"{prefix}-region"
            )
        if tenure:
            with columns[3]:
                band = st.selectbox(
                    "Customer tenure", ["All", *TENURE_BANDS], key=f"{prefix}-tenure"
                )
            return window, plan, region, band
    return window, plan, region
