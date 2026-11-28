"""Module 3: Company Detail Analysis, 3D Trajectory Stage, 5Y History, & Mentor Notes."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.services.screener_service import get_company_detail
from core.config import FormulaConfig
from core.screening_engine import ScreeningStrategySpec
from database.models import Company
from frontend.components.charts import (
    chart_debt_equity_trend,
    chart_five_year_profit,
    chart_five_year_sales,
    chart_roce_trend,
    chart_roe_trend,
    chart_sales_vs_profit,
)
from frontend.components.scene_3d import render_3d_telemetry_stage
from frontend.components.ui_helpers import format_num, render_provenance_banner


def render_company_analysis(
    session: Session,
    active_strategy: ScreeningStrategySpec,
    formula_config: FormulaConfig,
) -> None:
    st.title("Company Analysis")

    companies = session.scalars(
        select(Company).where(Company.is_active.is_(True)).order_by(Company.nse_symbol)
    ).all()
    if not companies:
        st.warning("No companies in database.")
        return

    symbols = [c.nse_symbol for c in companies]
    label_map = {c.nse_symbol: f"{c.nse_symbol} — {c.company_name}" for c in companies}
    default_sym = st.session_state.get("selected_symbol", symbols[0])
    if default_sym not in symbols:
        default_sym = symbols[0]

    selected_sym = st.selectbox(
        "Select Company (NSE Symbol)",
        options=symbols,
        index=symbols.index(default_sym),
        format_func=lambda s: label_map[s],
    )
    st.session_state["selected_symbol"] = selected_sym

    detail = get_company_detail(
        session, selected_sym, strategy=active_strategy, formula_config=formula_config
    )
    if detail is None:
        st.error("Unable to load company financial details.")
        return

    comp = detail["company"]
    notes = detail["mentor_notes"]
    computed = detail["computed"]

    price_status = comp.get("price_status") or "Unavailable"
    if price_status == "Delayed":
        st.markdown(
            f'<span class="badge badge-verified">VERIFIED PRICE · DELAYED (1–3 MIN)</span> '
            f'<span style="color:#94A3B8;font-size:0.85rem;">Official NSE Market Data MCP · {comp.get("price_as_of") or ""}</span>',
            unsafe_allow_html=True,
        )
    render_provenance_banner(comp["verification_status"], comp["data_label"])

    # Interactive 3D Company Financial Stage driven strictly by 5-year revenue & latest ROE
    chron_all = detail["chronological_records"]
    if chron_all:
        rev_bars = [
            {
                "label": r["fy_label"],
                "value": float(r["revenue"] or 0.0),
                "highlight": (r.get("net_profit") or 0.0) < 0,
            }
            for r in chron_all
        ]
        render_3d_telemetry_stage(
            title=f"{comp['company_name']} ({comp['nse_symbol']})",
            subtitle=(
                f"{comp['sector']} · {comp['industry']} · "
                f"5Y Revenue trajectory ({chron_all[0]['fy_label']}–{chron_all[-1]['fy_label']})"
            ),
            bars=rev_bars,
            ring_label=f"Latest ROE ({computed.latest_fy or 'FY'})",
            ring_pct=float(computed.latest_roe or 0.0),
            height=240,
        )

    # Company Overview Header
    st.subheader(f"{comp['company_name']} (`{comp['nse_symbol']}`)", anchor=False)
    o1, o2, o3, o4 = st.columns(4)
    o1.metric(
        "Sector / Industry",
        f"{comp['sector']}",
        f"{comp['industry']}" + (f" · ISIN: {comp['isin']}" if comp.get("isin") else ""),
    )
    o2.metric(
        f"Market Cap ({formula_config.currency_display})",
        format_num(comp["market_cap_cr"], decimals=0),
        comp["market_cap_category"],
    )
    price_status = comp.get("price_status") or "Unavailable"
    price_sub = (
        f"{price_status} · {comp['delay_note']}"
        if comp.get("delay_note")
        else (
            f"{price_status} · As of {comp['price_as_of']}"
            if comp["price_as_of"]
            else "Unavailable"
        )
    )
    o3.metric(
        "Market Price (₹)",
        format_num(comp["market_price"]),
        price_sub,
    )
    last_dt = comp["last_updated"]
    o4.metric(
        "Statement & Last Update",
        comp["statement_type"].title(),
        last_dt.strftime("%Y-%m-%d") if last_dt else "N/A",
    )

    # Detailed Delayed/EOD Market Snapshot when available
    if comp.get("previous_close") is not None or comp.get("volume") is not None:
        m_c1, m_c2, m_c3, m_c4, m_c5 = st.columns(5)
        m_c1.metric("Prev Close (₹)", format_num(comp.get("previous_close")))
        m_c2.metric(
            "Day Open / High",
            f"{format_num(comp.get('open_price'))} / {format_num(comp.get('high_price'))}",
        )
        m_c3.metric("Day Low (₹)", format_num(comp.get("low_price")))
        m_c4.metric("% Change", format_num(comp.get("pct_change"), suffix="%"))
        m_c5.metric("Volume", format_num(comp.get("volume"), decimals=0))

    # Mentor Notes (Deterministic Rule-Based Pass/Fail Explanation)
    st.markdown(
        '<div class="section-header">Mentor Notes (Rule-Based Evaluation)</div>',
        unsafe_allow_html=True,
    )
    if notes["status"] == "PASS":
        st.success(notes["headline"])
    elif notes["status"] == "FAIL":
        st.error(notes["headline"])
    else:
        st.warning(notes["headline"])

    n1, n2 = st.columns(2)
    with n1:
        if notes["passed_reasons"]:
            st.markdown("**Conditions Passed:**")
            for item in notes["passed_reasons"]:
                st.markdown(f"- {item}")
        if notes["failed_reasons"]:
            st.markdown("**Conditions Failed:**")
            for item in notes["failed_reasons"]:
                st.markdown(f"- {item}")
        if notes["missing_reasons"]:
            st.markdown("**Unavailable / Missing Rules:**")
            for item in notes["missing_reasons"]:
                st.markdown(f"- {item}")
    with n2:
        st.markdown("**Factual 5-Year Summary:**")
        for t in notes["trend_notes"]:
            st.markdown(f"- {t}")
        st.caption(notes["disclaimer"])

    # 5-Year Financial Table (Latest Year First)
    st.markdown(
        '<div class="section-header">Five-Year Financial History (Latest Year First)</div>',
        unsafe_allow_html=True,
    )
    five_yr = detail["five_year_latest_first"]
    if not five_yr:
        st.info("No historical financial records available for this company.")
    else:
        fy_cols = [r["fy_label"] for r in five_yr]
        metric_spec = [
            ("Revenue / Sales (₹ Cr)", "revenue", 2),
            ("Net Profit (₹ Cr)", "net_profit", 2),
            ("ROE (%)", "roe", 2),
            ("ROCE (%)", "roce", 2),
            ("Debt (₹ Cr)", "debt", 2),
            ("Equity (₹ Cr)", "equity", 2),
            ("Debt / Equity", "debt_to_equity", 2),
            ("EPS (₹)", "eps", 2),
            ("PE", "pe", 2),
        ]
        table_rows = []
        for label, key, dec in metric_spec:
            row_dict = {"Financial Metric": label}
            for rec in five_yr:
                row_dict[rec["fy_label"]] = format_num(rec.get(key), decimals=dec)
            table_rows.append(row_dict)
        st.dataframe(
            pd.DataFrame(table_rows)[["Financial Metric"] + fy_cols],
            use_container_width=True,
            hide_index=True,
        )

        # Interactive Plotly Charts (Chronological order)
        st.markdown(
            '<div class="section-header">Interactive 5-Year Financial Charts</div>',
            unsafe_allow_html=True,
        )
        ch1, ch2 = st.columns(2)
        with ch1:
            st.plotly_chart(chart_five_year_sales(chron_all), use_container_width=True)
            st.plotly_chart(chart_roe_trend(chron_all), use_container_width=True)
            st.plotly_chart(chart_debt_equity_trend(chron_all), use_container_width=True)
        with ch2:
            st.plotly_chart(chart_five_year_profit(chron_all), use_container_width=True)
            st.plotly_chart(chart_roce_trend(chron_all), use_container_width=True)
            st.plotly_chart(chart_sales_vs_profit(chron_all), use_container_width=True)

    # Historical EOD Prices & Quarterly Statements (when available from official NSE Bhavcopy / Filings)
    hist_prices = detail.get("historical_prices") or []
    with st.expander(f"Historical End-of-Day Prices ({len(hist_prices)} days)"):
        if hist_prices:
            st.dataframe(pd.DataFrame(hist_prices), use_container_width=True, hide_index=True)
        else:
            st.info(
                "No EOD historical price bars cached for this symbol yet. "
                "Sync via Data Management → Sync Bhavcopy EOD History (NSE MCP)."
            )

    q_records = detail.get("quarterly_records") or []
    with st.expander(f"Quarterly Financial Statements ({len(q_records)} records)"):
        if q_records:
            st.dataframe(pd.DataFrame(q_records), use_container_width=True, hide_index=True)
        else:
            st.info(
                "No quarterly financial filings imported for this symbol yet. "
                "Upload official NSE/BSE quarterly filings via Excel Import."
            )

    # Record-level Data Provenance
    with st.expander("View Financial Data Provenance & Audit Records"):
        prov = detail["provenance_records"]
        if prov:
            st.dataframe(pd.DataFrame(prov), use_container_width=True, hide_index=True)
        else:
            st.info("No provenance rows recorded.")
