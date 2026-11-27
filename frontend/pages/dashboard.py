"""Module 1: Main Financial Analytics Dashboard."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy.orm import Session

from backend.services.screener_service import get_dashboard_summary
from core.screening_engine import ScreeningStrategySpec
from frontend.components.charts import chart_mcap_distribution, chart_sector_distribution
from frontend.components.ui_helpers import (
    format_num,
    navigate_to_company,
    render_kpi_card,
    render_provenance_banner,
)


def render_dashboard(session: Session, active_strategy: ScreeningStrategySpec) -> None:
    st.title("Main Dashboard")
    st.caption(
        "Database-driven Indian equity screening overview. "
        "Financial accuracy and provenance are tracked for every record."
    )
    render_provenance_banner()

    summary = get_dashboard_summary(session, strategy=active_strategy)
    kpis = summary["kpis"]

    c1, c2, c3 = st.columns(3)
    with c1:
        render_kpi_card(
            "Total Listed Companies",
            f"{kpis['total_companies']:,}",
            "Active NSE symbols in database",
        )
    with c2:
        render_kpi_card(
            "Total Companies Screened",
            f"{kpis['total_screened']:,}",
            f"Strategy: {summary['active_strategy_name']} ({kpis['elapsed_ms']:.1f} ms)",
        )
    with c3:
        render_kpi_card(
            "Companies Passing",
            f"{kpis['passing_count']:,}",
            f"{(kpis['passing_count'] / max(1, kpis['total_screened']) * 100):.1f}% pass rate",
        )

    c4, c5, c6 = st.columns(3)
    with c4:
        render_kpi_card(
            "Companies Failing",
            f"{kpis['failing_count']:,}",
            "Includes failed rules & insufficient data",
        )
    with c5:
        render_kpi_card(
            "Active Screening Strategies",
            f"{kpis['active_strategies']:,}",
            "Saved in database",
        )
    with c6:
        last_dt = kpis["last_update"]
        dt_str = last_dt.strftime("%Y-%m-%d %H:%M UTC") if last_dt else "Not updated"
        render_kpi_card(
            "Last Successful Data Update",
            dt_str,
            f"Latest source: {kpis['last_import_name']}",
        )

    # Distribution Charts
    st.markdown(
        '<div class="section-header">Portfolio Universe Distribution</div>', unsafe_allow_html=True
    )
    ch1, ch2 = st.columns(2)
    with ch1:
        if summary["sector_distribution"]:
            st.plotly_chart(
                chart_sector_distribution(summary["sector_distribution"]),
                use_container_width=True,
            )
        else:
            st.info("No sector distribution data available.")
    with ch2:
        if summary["mcap_distribution"]:
            st.plotly_chart(
                chart_mcap_distribution(summary["mcap_distribution"]),
                use_container_width=True,
            )
        else:
            st.info("No market-cap distribution data available.")

    # ROE & Growth Comparison among Top Qualifying Companies
    top20 = summary["top_20_passing"]
    if top20:
        st.markdown(
            '<div class="section-header">Top Qualifying Companies — ROE & Growth Comparison</div>',
            unsafe_allow_html=True,
        )
        comp_df = pd.DataFrame(
            [
                {
                    "Symbol": o.company.nse_symbol,
                    "ROE (%)": o.company.roe,
                    "ROCE (%)": o.company.roce,
                    "5Y Sales CAGR (%)": o.company.sales_cagr_5y,
                    "5Y Profit CAGR (%)": o.company.profit_cagr_5y,
                }
                for o in top20[:12]
            ]
        )
        g1, g2 = st.columns(2)
        with g1:
            fig_roe = go.Figure()
            fig_roe.add_trace(
                go.Bar(
                    x=comp_df["Symbol"],
                    y=comp_df["ROE (%)"],
                    name="ROE (%)",
                    marker_color="#1B365D",
                )
            )
            fig_roe.add_trace(
                go.Bar(
                    x=comp_df["Symbol"],
                    y=comp_df["ROCE (%)"],
                    name="ROCE (%)",
                    marker_color="#0D9488",
                )
            )
            fig_roe.update_layout(
                title="ROE vs ROCE (Top Passing Companies)",
                barmode="group",
                template="plotly_white",
                height=320,
            )
            st.plotly_chart(fig_roe, use_container_width=True)
        with g2:
            fig_gr = go.Figure()
            fig_gr.add_trace(
                go.Bar(
                    x=comp_df["Symbol"],
                    y=comp_df["5Y Sales CAGR (%)"],
                    name="5Y Sales CAGR (%)",
                    marker_color="#64748B",
                )
            )
            fig_gr.add_trace(
                go.Bar(
                    x=comp_df["Symbol"],
                    y=comp_df["5Y Profit CAGR (%)"],
                    name="5Y Profit CAGR (%)",
                    marker_color="#1B365D",
                )
            )
            fig_gr.update_layout(
                title="5-Year Sales vs Profit CAGR (Top Passing)",
                barmode="group",
                template="plotly_white",
                height=320,
            )
            st.plotly_chart(fig_gr, use_container_width=True)

    # Top 20 Qualifying Companies with VIEW DETAILS
    st.markdown(
        f'<div class="section-header">Top 20 Qualifying Companies ({len(top20)} shown)</div>',
        unsafe_allow_html=True,
    )
    if not top20:
        st.warning(
            "No companies passed the current active screening criteria. Adjust filters in Stock Screener."
        )
    else:
        hdr = st.columns([2.2, 1.2, 1.5, 1.3, 0.9, 0.9, 0.9, 0.9, 1.1, 1.2])
        headers = [
            "Company",
            "Symbol",
            "Sector",
            "MCap (₹ Cr)",
            "PE",
            "ROE%",
            "ROCE%",
            "D/E",
            "5Y Sales%",
            "Action",
        ]
        for col, h in zip(hdr, headers, strict=True):
            col.markdown(f"**{h}**")

        for idx, out in enumerate(top20):
            c = out.company
            cols = st.columns([2.2, 1.2, 1.5, 1.3, 0.9, 0.9, 0.9, 0.9, 1.1, 1.2])
            cols[0].write(c.company_name)
            cols[1].write(f"`{c.nse_symbol}`")
            cols[2].write(c.sector)
            cols[3].write(format_num(c.market_cap_cr, decimals=0))
            cols[4].write(format_num(c.pe))
            cols[5].write(format_num(c.roe))
            cols[6].write(format_num(c.roce))
            cols[7].write(format_num(c.debt_to_equity))
            cols[8].write(format_num(c.sales_cagr_5y))
            if cols[9].button("VIEW DETAILS", key=f"dash_view_{c.nse_symbol}_{idx}"):
                navigate_to_company(c.nse_symbol)

    # Recent Screenings & Data Updates
    st.markdown(
        '<div class="section-header">Recent Screening Runs & Data Updates</div>',
        unsafe_allow_html=True,
    )
    r1, r2 = st.columns(2)
    with r1:
        st.subheader("Recent Screened Runs", anchor=False)
        if summary["recent_runs"]:
            st.dataframe(
                pd.DataFrame(summary["recent_runs"]), use_container_width=True, hide_index=True
            )
        else:
            st.info(
                "No persisted screening runs yet. Enable 'Save run snapshot' in Stock Screener."
            )
    with r2:
        st.subheader("Recent Data Imports", anchor=False)
        if summary["recent_imports"]:
            st.dataframe(
                pd.DataFrame(summary["recent_imports"]), use_container_width=True, hide_index=True
            )
        else:
            st.info(
                "Currently using built-in 120-company demo dataset. Upload spreadsheets via Excel Import."
            )
