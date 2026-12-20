"""Reusable components for the Streamlit dashboard."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px


def load_css():
    """Load custom CSS."""
    import os
    css_path = os.path.join(os.path.dirname(__file__), "..", "styles", "custom.css")
    with open(css_path) as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)


def render_header(title, subtitle=""):
    """Render the branded header."""
    st.markdown(
        f"""
        <div class="moil-header">
            <h1>🏭 {title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_risk_badge(risk_level):
    """Render a colored risk badge."""
    cls = {"HIGH": "risk-high", "MEDIUM": "risk-medium", "LOW": "risk-low"}.get(risk_level.upper(), "risk-low")
    return f'<span class="risk-badge {cls}">{risk_level.upper()}</span>'


def render_kpi_cards(cards):
    """Render a row of KPI metric cards.
    cards: list of (label, value, delta)
    """
    cols = st.columns(len(cards))
    for col, (label, value, delta) in zip(cols, cards):
        col.metric(label=label, value=value, delta=delta)


def production_gauge(probability, risk_label):
    """Render a production shortfall gauge."""
    color = "#15803D" if risk_label == "LOW" else ("#B45309" if risk_label == "MEDIUM" else "#B91C1C")
    fig = go.Figure(go.Indicator(
        mode="gauge+number+delta",
        value=probability * 100,
        domain={"x": [0, 1], "y": [0, 1]},
        title={"text": "Shortfall Probability (%)"},
        delta={"reference": 50},
        gauge={
            "axis": {"range": [0, 100]},
            "bar": {"color": color},
            "steps": [
                {"range": [0, 33], "color": "#DCFCE7"},
                {"range": [33, 66], "color": "#FEF3C7"},
                {"range": [66, 100], "color": "#FEE2E2"},
            ],
            "threshold": {"line": {"color": color, "width": 4}, "thickness": 0.75, "value": probability * 100},
        },
    ))
    fig.update_layout(height=280, margin=dict(t=30, b=10, l=10, r=10))
    return fig


def production_trend_chart(df, target_col="ProductionTarget", actual_col="ActualProduction", date_col="Date"):
    """Plot production trend with target vs actual."""
    df = df.copy()
    df[date_col] = pd.to_datetime(df[date_col])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df[date_col], y=df[actual_col], name="Actual", mode="lines", line=dict(color="#047857", width=2)))
    fig.add_trace(go.Scatter(x=df[date_col], y=df[target_col], name="Target", mode="lines", line=dict(color="#D97706", width=2, dash="dash")))
    fig.update_layout(
        title="Production vs Target",
        xaxis_title="Date",
        yaxis_title="Tonnes",
        template="plotly_white",
        hovermode="x unified",
        height=350,
    )
    return fig


def shortfall_waterfall(target, predicted):
    """Render waterfall chart showing contribution to shortfall."""
    shortfall = max(target - predicted, 0)
    fig = go.Figure(go.Waterfall(
        name="Production",
        orientation="v",
        measure=["relative", "relative", "total"],
        x=["Target", "Actual", "Shortfall"],
        text=[f"{target:,.0f}", f"-{target - predicted:,.0f}", f"{shortfall:,.0f}"],
        y=[target, predicted - target, shortfall],
        connector={"line": {"color": "rgb(63, 63, 63)"}},
        increasing={"marker": {"color": "#047857"}},
        decreasing={"marker": {"color": "#B91C1C"}},
        totals={"marker": {"color": "#D97706"}},
    ))
    fig.update_layout(
        title="Shortfall Analysis (tonnes)",
        template="plotly_white",
        height=350,
    )
    return fig


def feature_importance_chart(importances):
    """Render horizontal bar chart of feature importances."""
    if isinstance(importances, dict):
        items = sorted(importances.items(), key=lambda x: x[1], reverse=True)[:10]
        labels = [k for k, _ in items]
        values = [v for _, v in items]
    else:
        return None
    fig = px.bar(x=values, y=labels, orientation="h", labels={"x": "Importance", "y": "Feature"})
    fig.update_layout(template="plotly_white", height=350, margin=dict(l=140))
    return fig
