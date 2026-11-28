"""Reusable Dark-HUD Plotly financial chart builders (2D & interactive 3D)."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

CYAN = "#38BDF8"
INDIGO = "#818CF8"
TEAL = "#10B981"
CORAL = "#FB7185"
AMBER = "#F59E0B"
SLATE_GRID = "rgba(148, 163, 184, 0.14)"
TEXT_LIGHT = "#E2E8F0"
TEXT_MUTED = "#94A3B8"


def _base_layout(
    fig: go.Figure, title: str, y_title: str, x_title: str = "Fiscal Year"
) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color=TEXT_LIGHT)),
        yaxis=dict(
            title=y_title,
            gridcolor=SLATE_GRID,
            zerolinecolor="rgba(148, 163, 184, 0.24)",
            tickfont=dict(color=TEXT_MUTED),
            title_font=dict(color=TEXT_MUTED),
        ),
        xaxis=dict(
            title=x_title,
            gridcolor=SLATE_GRID,
            tickfont=dict(color=TEXT_MUTED),
            title_font=dict(color=TEXT_MUTED),
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(6, 10, 23, 0.35)",
        font=dict(color=TEXT_LIGHT),
        height=330,
        margin=dict(l=42, r=20, t=48, b=42),
        hovermode="x unified",
        hoverlabel=dict(bgcolor="#0F172A", bordercolor=CYAN, font_color="#F8FAFC"),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            font=dict(color=TEXT_MUTED),
        ),
    )
    return fig


def chart_five_year_sales(records: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(records)
    fig = go.Figure(
        go.Bar(
            x=df["fy_label"],
            y=df["revenue"],
            name="Revenue (₹ Cr)",
            marker=dict(
                color=CYAN,
                line=dict(color="rgba(125, 211, 252, 0.85)", width=1),
            ),
            hovertemplate="FY: %{x}<br>Revenue: ₹%{y:,.2f} Cr<extra></extra>",
        )
    )
    return _base_layout(fig, "5-Year Revenue / Sales (₹ Cr)", "₹ Crores")


def chart_five_year_profit(records: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(records)
    colors = [TEAL if (v is not None and v >= 0) else CORAL for v in df["net_profit"]]
    fig = go.Figure(
        go.Bar(
            x=df["fy_label"],
            y=df["net_profit"],
            name="Net Profit (₹ Cr)",
            marker=dict(color=colors, line=dict(color="rgba(255,255,255,0.22)", width=1)),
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
            line=dict(color=CYAN, width=3),
            marker=dict(size=8, color="#BAE6FD", line=dict(color=CYAN, width=2)),
            fill="tozeroy",
            fillcolor="rgba(56, 189, 248, 0.14)",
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
            line=dict(color=TEAL, width=3),
            marker=dict(size=8, color="#A7F3D0", line=dict(color=TEAL, width=2)),
            fill="tozeroy",
            fillcolor="rgba(16, 185, 129, 0.13)",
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
            line=dict(color=AMBER, width=3),
            marker=dict(size=8, color="#FDE68A", line=dict(color=AMBER, width=2)),
            fill="tozeroy",
            fillcolor="rgba(245, 158, 11, 0.12)",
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
            marker_color=INDIGO,
            hovertemplate="FY: %{x}<br>Revenue: ₹%{y:,.2f} Cr<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=df["fy_label"],
            y=df["net_profit"],
            name="Net Profit (₹ Cr)",
            marker_color=CORAL,
            hovertemplate="FY: %{x}<br>Net Profit: ₹%{y:,.2f} Cr<extra></extra>",
        )
    )
    fig.update_layout(barmode="group")
    return _base_layout(fig, "Sales vs Net Profit Comparison (₹ Cr)", "₹ Crores")


def chart_sector_distribution(sector_rows: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(sector_rows)
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=df["Sector"],
            y=df["Total"],
            name="Total Companies",
            marker_color="rgba(129, 140, 248, 0.35)",
            marker_line=dict(color=INDIGO, width=1),
        )
    )
    fig.add_trace(
        go.Bar(
            x=df["Sector"],
            y=df["Passing"],
            name="Passing Screen",
            marker_color=CYAN,
            marker_line=dict(color="#BAE6FD", width=1),
        )
    )
    fig = _base_layout(
        fig, "Sector-wise Company & Passing Distribution", "Companies", x_title="Sector"
    )
    fig.update_layout(barmode="overlay", xaxis_tickangle=-25, margin=dict(l=38, r=20, t=48, b=62))
    return fig


def chart_mcap_distribution(mcap_rows: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(mcap_rows)
    fig = px.pie(
        df,
        names="Category",
        values="Count",
        title="Market-Cap Category Distribution",
        hole=0.55,
        color_discrete_sequence=[CYAN, CORAL, INDIGO],
    )
    fig.update_traces(
        textfont=dict(color="#F8FAFC"),
        marker=dict(line=dict(color="#060A17", width=2)),
    )
    fig.update_layout(
        title=dict(font=dict(size=14, color=TEXT_LIGHT)),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=TEXT_LIGHT),
        height=330,
        margin=dict(l=20, r=20, t=48, b=20),
        legend=dict(font=dict(color=TEXT_MUTED)),
    )
    return fig


def chart_dashboard_roe_roce(comp_df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(
        go.Bar(x=comp_df["Symbol"], y=comp_df["ROE (%)"], name="ROE (%)", marker_color=CYAN)
    )
    fig.add_trace(
        go.Bar(x=comp_df["Symbol"], y=comp_df["ROCE (%)"], name="ROCE (%)", marker_color=TEAL)
    )
    fig.update_layout(barmode="group")
    return _base_layout(fig, "ROE vs ROCE (Top Passing Companies)", "Ratio (%)", x_title="Symbol")


def chart_dashboard_growth(comp_df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=comp_df["Symbol"],
            y=comp_df["5Y Sales CAGR (%)"],
            name="5Y Sales CAGR (%)",
            marker_color=INDIGO,
        )
    )
    fig.add_trace(
        go.Bar(
            x=comp_df["Symbol"],
            y=comp_df["5Y Profit CAGR (%)"],
            name="5Y Profit CAGR (%)",
            marker_color=CORAL,
        )
    )
    fig.update_layout(barmode="group")
    return _base_layout(
        fig, "5-Year Sales vs Profit CAGR (Top Passing)", "CAGR (%)", x_title="Symbol"
    )


def chart_3d_factor_universe(outcomes: list[Any]) -> go.Figure:
    """Interactive 3D Scatter exploring ROE x ROCE x 5Y Sales Growth across screened companies."""
    rows = []
    for o in outcomes:
        c = o.company
        if c.roe is None or c.roce is None or c.sales_cagr_5y is None:
            continue
        rows.append(
            {
                "Symbol": c.nse_symbol,
                "Company": c.company_name,
                "Sector": c.sector,
                "ROE": c.roe,
                "ROCE": c.roce,
                "SalesGrowth5Y": c.sales_cagr_5y,
                "DebtEquity": c.debt_to_equity if c.debt_to_equity is not None else 0.0,
                "Status": o.status,
            }
        )

    fig = go.Figure()
    if rows:
        df = pd.DataFrame(rows)
        for status, color in [("PASS", CYAN), ("FAIL", CORAL), ("INSUFFICIENT_DATA", AMBER)]:
            sub = df[df["Status"] == status]
            if sub.empty:
                continue
            fig.add_trace(
                go.Scatter3d(
                    x=sub["ROE"],
                    y=sub["ROCE"],
                    z=sub["SalesGrowth5Y"],
                    mode="markers",
                    name=status,
                    text=sub["Symbol"] + " (" + sub["Sector"] + ")",
                    hovertemplate=(
                        "<b>%{text}</b><br>"
                        "ROE: %{x:.2f}%<br>"
                        "ROCE: %{y:.2f}%<br>"
                        "5Y Sales CAGR: %{z:.2f}%<extra></extra>"
                    ),
                    marker=dict(
                        size=6 if status == "PASS" else 4.5,
                        color=color,
                        opacity=0.92 if status == "PASS" else 0.68,
                        line=dict(color="#060A17", width=0.5),
                    ),
                )
            )

    fig.update_layout(
        title=dict(
            text="Interactive 3D Fundamental Space (ROE × ROCE × 5Y Sales Growth)",
            font=dict(size=14, color=TEXT_LIGHT),
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color=TEXT_LIGHT),
        height=420,
        margin=dict(l=0, r=0, t=46, b=0),
        scene=dict(
            bgcolor="rgba(6, 10, 23, 0.55)",
            xaxis=dict(title="ROE (%)", gridcolor=SLATE_GRID, backgroundcolor="rgba(10,16,36,0.5)"),
            yaxis=dict(
                title="ROCE (%)", gridcolor=SLATE_GRID, backgroundcolor="rgba(10,16,36,0.5)"
            ),
            zaxis=dict(
                title="5Y Sales CAGR (%)",
                gridcolor=SLATE_GRID,
                backgroundcolor="rgba(10,16,36,0.5)",
            ),
            camera=dict(eye=dict(x=1.45, y=1.45, z=1.1)),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.0,
            xanchor="right",
            x=1,
            font=dict(color=TEXT_MUTED),
        ),
    )
    return fig
