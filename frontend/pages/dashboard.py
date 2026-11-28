"""Module 1: Main Financial Analytics Dashboard (3D Glass HUD Enhanced)."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from sqlalchemy.orm import Session

from backend.services.screener_service import get_dashboard_summary
from core.screening_engine import ScreeningStrategySpec
from frontend.components.charts import (
    chart_3d_factor_universe,
    chart_dashboard_growth,
    chart_dashboard_roe_roce,
    chart_mcap_distribution,
    chart_sector_distribution,
)
from frontend.components.scene_3d import render_3d_telemetry_stage
from frontend.components.ui_helpers import (
    format_num,
    navigate_to_company,
    render_database_provenance_banner,
    render_kpi_card,
)


def render_dashboard(session: Session, active_strategy: ScreeningStrategySpec) -> None:
    st.title("Main Dashboard")
    st.caption(
        "Database-driven Indian equity screening overview. "
        "Financial accuracy and provenance are tracked for every record."
    )
    verified_only = st.checkbox(
        "Verified Real Data Only (exclude DEMO / UNVERIFIED records)",
        value=bool(st.session_state.get("verified_only_mode", False)),
        key="dash_verified_only",
    )
    st.session_state["verified_only_mode"] = verified_only
    render_database_provenance_banner(session, verified_only=verified_only)

    summary = get_dashboard_summary(session, strategy=active_strategy, verified_only=verified_only)
    kpis = summary["kpis"]
    pass_rate = (kpis["passing_count"] / max(1, kpis["total_screened"])) * 100.0

    # Interactive 3D Telemetry Stage (driven strictly by real DB sector & pass-rate metrics)
    sector_bars = [
        {
            "label": row["Sector"][:10],
            "value": float(row["Passing"]),
            "highlight": row["Passing"] > 0,
        }
        for row in summary["sector_distribution"]
    ]
    render_3d_telemetry_stage(
        title=f"NSE Fundamental Command — {summary['active_strategy_name']}",
        subtitle=(
            f"{kpis['total_screened']:,} companies evaluated in {kpis['elapsed_ms']:.1f} ms · "
            f"{kpis['passing_count']:,} qualifying companies across {len(sector_bars)} sectors."
        ),
        bars=sector_bars,
        ring_label="Screen Pass Rate",
        ring_pct=pass_rate,
        height=255,
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        render_kpi_card(
            "Total Listed Companies",
            f"{kpis['total_companies']:,}",
            "Active NSE symbols in database",
            accent_color="#38BDF8",
            delay_ms=0,
        )
    with c2:
        render_kpi_card(
            "Total Companies Screened",
            f"{kpis['total_screened']:,}",
            f"Strategy: {summary['active_strategy_name']} ({kpis['elapsed_ms']:.1f} ms)",
            accent_color="#818CF8",
            delay_ms=70,
        )
    with c3:
        render_kpi_card(
            "Companies Passing",
            f"{kpis['passing_count']:,}",
            f"{pass_rate:.1f}% pass rate",
            ring_pct=pass_rate,
            accent_color="#10B981",
            delay_ms=140,
        )

    c4, c5, c6 = st.columns(3)
    with c4:
        fail_rate = (kpis["failing_count"] / max(1, kpis["total_screened"])) * 100.0
        render_kpi_card(
            "Companies Failing",
            f"{kpis['failing_count']:,}",
            "Includes failed rules & insufficient data",
            ring_pct=fail_rate,
            accent_color="#FB7185",
            delay_ms=210,
        )
    with c5:
        render_kpi_card(
            "Active Screening Strategies",
            f"{kpis['active_strategies']:,}",
            "Saved in database",
            accent_color="#F59E0B",
            delay_ms=280,
        )
    with c6:
        last_dt = kpis["last_update"]
        dt_str = last_dt.strftime("%Y-%m-%d %H:%M UTC") if last_dt else "Not updated"
        render_kpi_card(
            "Last Successful Data Update",
            dt_str,
            f"Latest source: {kpis['last_import_name']}",
            accent_color="#38BDF8",
            delay_ms=350,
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

    # Interactive 3D Fundamental Space Explorer (ROE x ROCE x 5Y Sales Growth)
    if summary["all_outcomes"]:
        with st.expander(
            "Interactive Fundamental Space (ROE × ROCE × 5Y Sales Growth)", expanded=True
        ):
            st.plotly_chart(
                chart_3d_factor_universe(summary["all_outcomes"]),
                use_container_width=True,
            )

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
            st.plotly_chart(chart_dashboard_roe_roce(comp_df), use_container_width=True)
        with g2:
            st.plotly_chart(chart_dashboard_growth(comp_df), use_container_width=True)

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
                "No persisted screening runs yet. Enable 'Log Screening Run to DB' in Stock Screener."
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
