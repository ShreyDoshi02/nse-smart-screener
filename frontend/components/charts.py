"""Reusable Plotly financial chart builders for Dashboard and Company Detail."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

NAVY = "#1B365D"
TEAL = "#0D9488"
SLATE = "#64748B"
AMBER = "#D97706"
CRIMSON = "#B91C1C"


def _base_layout(fig: go.Figure, title: str, y_title: str) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color=NAVY)),
        yaxis_title=y_title,
        xaxis_title="Fiscal Year",
        template="plotly_white",
        height=320,
        margin=dict(l=40, r=20, t=45, b=40),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return fig


def chart_five_year_sales(records: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(records)
    fig = go.Figure(
        go.Bar(
            x=df["fy_label"],
            y=df["revenue"],
            name="Revenue (₹ Cr)",
            marker_color=NAVY,
            hovertemplate="FY: %{x}<br>Revenue: ₹%{y:,.2f} Cr<extra></extra>",
        )
    )
    return _base_layout(fig, "5-Year Revenue / Sales (₹ Cr)", "₹ Crores")


def chart_five_year_profit(records: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(records)
    colors = [TEAL if (v is not None and v >= 0) else CRIMSON for v in df["net_profit"]]
    fig = go.Figure(
        go.Bar(
            x=df["fy_label"],
            y=df["net_profit"],
            name="Net Profit (₹ Cr)",
            marker_color=colors,
            hovertemplate="FY: %{x}<br>Net Profit: ₹%{y:,.2f} Cr<extra></extra>",
        )
    )
    return _base_layout(fig, "5-Year Net Profit (₹ Cr)", "₹ Crores")


def chart_roe_trend(records: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(records)
    fig = go.Figure(
        go.Scatter(
            x=df["fy_label"],
            y=df["roe"],
            mode="lines+markers",
            name="ROE (%)",
            line=dict(color=NAVY, width=2.5),
            marker=dict(size=8),
            hovertemplate="FY: %{x}<br>ROE: %{y:.2f}%<extra></extra>",
        )
    )
    return _base_layout(fig, "5-Year ROE Trend (%)", "ROE (%)")


def chart_roce_trend(records: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(records)
    fig = go.Figure(
        go.Scatter(
            x=df["fy_label"],
            y=df["roce"],
            mode="lines+markers",
            name="ROCE (%)",
            line=dict(color=TEAL, width=2.5),
            marker=dict(size=8),
            hovertemplate="FY: %{x}<br>ROCE: %{y:.2f}%<extra></extra>",
        )
    )
    return _base_layout(fig, "5-Year ROCE Trend (%)", "ROCE (%)")


def chart_debt_equity_trend(records: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(records)
    fig = go.Figure(
        go.Scatter(
            x=df["fy_label"],
            y=df["debt_to_equity"],
            mode="lines+markers",
            name="Debt / Equity",
            line=dict(color=AMBER, width=2.5),
            marker=dict(size=8),
            hovertemplate="FY: %{x}<br>Debt/Equity: %{y:.2f}x<extra></extra>",
        )
    )
    return _base_layout(fig, "5-Year Debt / Equity Trend", "Ratio (x)")


def chart_sales_vs_profit(records: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(records)
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=df["fy_label"],
            y=df["revenue"],
            name="Revenue (₹ Cr)",
            marker_color="#94A3B8",
            hovertemplate="FY: %{x}<br>Revenue: ₹%{y:,.2f} Cr<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=df["fy_label"],
            y=df["net_profit"],
            name="Net Profit (₹ Cr)",
            marker_color=NAVY,
            hovertemplate="FY: %{x}<br>Net Profit: ₹%{y:,.2f} Cr<extra></extra>",
        )
    )
    fig.update_layout(barmode="group")
    return _base_layout(fig, "Sales vs Net Profit Comparison (₹ Cr)", "₹ Crores")


def chart_sector_distribution(sector_rows: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(sector_rows)
    fig = go.Figure()
    fig.add_trace(
        go.Bar(x=df["Sector"], y=df["Total"], name="Total Companies", marker_color="#CBD5E1")
    )
    fig.add_trace(go.Bar(x=df["Sector"], y=df["Passing"], name="Passing Screen", marker_color=NAVY))
    fig.update_layout(
        title="Sector-wise Company & Passing Distribution",
        barmode="overlay",
        template="plotly_white",
        height=330,
        margin=dict(l=35, r=20, t=45, b=60),
        xaxis_tickangle=-25,
    )
    return fig


def chart_mcap_distribution(mcap_rows: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(mcap_rows)
    fig = px.pie(
        df,
        names="Category",
        values="Count",
        title="Market-Cap Category Distribution",
        hole=0.48,
        color_discrete_sequence=[NAVY, TEAL, AMBER],
    )
    fig.update_layout(template="plotly_white", height=330, margin=dict(l=20, r=20, t=45, b=20))
    return fig
