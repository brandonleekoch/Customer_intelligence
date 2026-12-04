"""Shared theme, components, charts and accessibility conventions."""

from html import escape

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.services.data import STAGE_COMMANDS, DataIssue
from dashboard.services.metrics import CURRENCY, METRIC_NAMES, PERCENT

BLUE, TEAL, ORANGE, VIOLET, SLATE = (
    "#3a79b5",
    "#169981",
    "#c36540",
    "#8b6abb",
    "#737e91",
)
COLORS = [BLUE, TEAL, ORANGE, VIOLET, SLATE, "#a14973"]


def title(name: str, description: str, context: str = "") -> None:
    text = f'<div class="ci-context">{escape(context)}</div>' if context else ""
    st.html(
        f'<header class="ci-hero"><h1>{escape(name)}</h1><p>{escape(description)}</p>{text}</header>'
    )


def cards(*values: tuple[str, str, str]) -> None:
    html = "".join(
        f'<dl class="ci-kpi"><dt>{escape(label)}</dt><dd>{escape(value)}</dd><small>{escape(note)}</small></dl>'
        for label, value, note in values
    )
    dark = st.context.theme.type == "dark" or st.get_option("theme.base") == "dark"
    palette = " ci-grid-dark" if dark else ""
    st.html(f'<div class="ci-grid ci-grid-{min(len(values), 4)}{palette}">{html}</div>')


def money(value) -> str:
    return f"${value:,.0f}" if pd.notna(value) else "—"


def count(value) -> str:
    return f"{value:,.0f}" if pd.notna(value) else "—"


def percent(value, precision=1) -> str:
    return f"{value:.{precision}%}" if pd.notna(value) else "—"


def chart(figure, *, key, y_format=None, x_format=None, height=310, zero=False):
    """Apply shared chart geometry while allowing Streamlit to supply theme colors."""
    figure.update_layout(
        height=height,
        margin=dict(l=8, r=14, t=20, b=8),
        hoverlabel=dict(namelength=-1),
        legend=dict(orientation="h", y=1.05, x=0, title_text=""),
        xaxis_title=None,
        yaxis_title=None,
    )
    if y_format:
        figure.update_yaxes(tickformat=y_format, hoverformat=y_format)
    if x_format:
        figure.update_xaxes(tickformat=x_format, hoverformat=x_format)
    if zero:
        figure.update_yaxes(rangemode="tozero")
    st.plotly_chart(
        figure,
        key=key,
        width="stretch",
        config={"displaylogo": False, "scrollZoom": False},
    )


def trend(
    frame,
    fields,
    key,
    *,
    labels=None,
    colors=COLORS,
    height=310,
    x="month",
    mode="lines+markers",
):
    """Create comparable trends on one unit scale with explicit legend labels."""
    fig = go.Figure()
    for i, field in enumerate(fields):
        label = (labels or {}).get(
            field, METRIC_NAMES.get(field, field.replace("_", " ").title())
        )
        fig.add_scatter(
            x=frame[x],
            y=frame[field],
            name=label,
            mode=mode,
            line=dict(color=colors[i % len(colors)], width=2.4),
            marker=dict(size=5),
            connectgaps=False,
        )
    fig.update_layout(hovermode="x unified")
    yformat = (
        ".1%" if fields[0] in PERCENT else "$,.0f" if fields[0] in CURRENCY else ",.0f"
    )
    chart(fig, key=key, height=height, y_format=yformat, zero=True)


def bars(frame, x, y, key, *, color=None, horizontal=False, y_format=None, height=300):
    labels = {
        field: METRIC_NAMES.get(field, field.replace("_", " ").title())
        for field in (x, y)
    }
    fig = px.bar(
        frame,
        x=x,
        y=y,
        color=color,
        orientation="h" if horizontal else "v",
        labels=labels,
        color_discrete_sequence=COLORS,
        barmode="group",
    )
    chart(fig, key=key, height=height, y_format=y_format, zero=not horizontal)


def heatmap(frame: pd.DataFrame, key: str):
    values = frame.pivot(
        index="cohort_month", columns="lifecycle_month", values="retention"
    ).sort_index(ascending=False)
    sizes = frame.pivot(
        index="cohort_month", columns="lifecycle_month", values="cohort_size"
    ).reindex_like(values)
    fig = go.Figure(
        go.Heatmap(
            x=values.columns,
            y=values.index.strftime("%b %Y"),
            z=values.to_numpy(),
            customdata=sizes.to_numpy(),
            colorscale="Teal",
            zmin=0,
            zmax=1,
            hoverongaps=False,
            xgap=2,
            ygap=2,
            colorbar=dict(tickformat=".0%"),
            hovertemplate="%{y} · age %{x} months<br>Retention %{z:.1%}<br>Cohort %{customdata:,}<extra></extra>",
        )
    )
    chart(fig, key=key, height=max(280, min(490, 110 + len(values) * 18)))
    st.caption(
        "Columns are months since acquisition. Blank cells fall outside the observed window or selected tenure."
    )


def table(frame, *, hide_index=True):
    st.dataframe(frame, width="stretch", hide_index=hide_index)


def download(frame, name: str, label="Download CSV"):
    st.download_button(
        label,
        frame.to_csv(index=False).encode(),
        f"{name}.csv",
        "text/csv",
        on_click="ignore",
        key=f"download-{name}",
    )


def section(name: str, description: str | None = None):
    st.subheader(name)
    if description:
        st.caption(description)


def setup_error(issue: DataIssue, stage: str):
    st.warning(str(issue))
    st.code(STAGE_COMMANDS[stage], language="bash")


def error_bars(frame, *, label, value="effect", key, currency=False, height=330):
    filtered = frame.dropna(subset=[value, "lower", "upper"]).copy()
    if filtered.empty:
        st.info("No interval estimates are available for this selection.")
        return
    fig = go.Figure(
        go.Scatter(
            x=filtered[value],
            y=filtered[label],
            mode="markers",
            marker=dict(size=9, color=TEAL),
            error_x=dict(
                type="data",
                array=np.maximum(0, filtered.upper - filtered[value]),
                arrayminus=np.maximum(0, filtered[value] - filtered.lower),
                color=TEAL,
                width=5,
            ),
        )
    )
    fig.add_vline(x=0, line_dash="dot", line_color=SLATE)
    fig.update_yaxes(autorange="reversed")
    chart(fig, key=key, height=height, x_format="$,.0f" if currency else ".0%")
