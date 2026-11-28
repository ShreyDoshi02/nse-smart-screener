"""Module 2: Flexible Fundamental Stock Screener."""

from __future__ import annotations

import math

import pandas as pd
import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.services.screener_service import (
    execute_and_optionally_persist_screening,
    list_strategies,
    save_strategy,
    strategy_model_to_spec,
)
from core.config import FormulaConfig
from core.excel_io import export_screener_results_excel
from core.screening_engine import (
    METRIC_LABELS,
    ScreeningConditionSpec,
    ScreeningStrategySpec,
    default_screening_strategy,
    screening_outcomes_to_rows,
)
from database.models import Company
from frontend.components.ui_helpers import (
    format_num,
    navigate_to_company,
    render_database_provenance_banner,
    render_kpi_card,
)


def _init_screener_state() -> None:
    if "screener_strategy" not in st.session_state:
        st.session_state["screener_strategy"] = default_screening_strategy()
    if "extra_conditions" not in st.session_state:
        st.session_state["extra_conditions"] = []


def render_screener(session: Session, formula_config: FormulaConfig) -> None:
    _init_screener_state()
    st.title("Stock Screener")
    st.caption(
        "Screen NSE-listed companies across multi-year fundamental ratios, consistency, "
        "leverage, valuation, and growth rules."
    )
    verified_only = st.checkbox(
        "Verified Real Data Only (exclude DEMO / UNVERIFIED records from screening)",
        value=bool(st.session_state.get("verified_only_mode", False)),
        key="scr_verified_only",
    )
    st.session_state["verified_only_mode"] = verified_only
    render_database_provenance_banner(session, verified_only=verified_only)

    # Load saved strategy selector
    saved_models = list_strategies(session)
    top_l, top_r = st.columns([2, 1])
    with top_l:
        strategy_names = ["(Custom / Active Filters)"] + [m.name for m in saved_models]
        chosen_name = st.selectbox("Load Saved Screening Strategy", strategy_names)
    with top_r:
        if (
            st.button("Apply Saved Strategy", use_container_width=True)
            and chosen_name != "(Custom / Active Filters)"
        ):
            matched = next((m for m in saved_models if m.name == chosen_name), None)
            if matched is not None:
                spec = strategy_model_to_spec(matched)
                st.session_state["screener_strategy"] = spec
                st.session_state["extra_conditions"] = []
                st.success(f"Loaded strategy: {matched.name}")
                st.rerun()

    current_spec: ScreeningStrategySpec = st.session_state["screener_strategy"]

    # Fetch distinct sectors, industries, market cap categories from DB
    all_companies = session.scalars(select(Company).where(Company.is_active.is_(True))).all()
    all_sectors = sorted({c.sector for c in all_companies})
    all_industries = sorted({c.industry for c in all_companies})
    all_caps = sorted({c.market_cap_category for c in all_companies})

    # Extract defaults from current_spec conditions for the structured controls
    def _find_cond(metric: str, op: str) -> ScreeningConditionSpec | None:
        return next(
            (c for c in current_spec.conditions if c.metric_key == metric and c.operator == op),
            None,
        )

    with st.expander("Screening Parameters & Rule Builder", expanded=True):
        c_logic, c_missing, c_reset = st.columns([1.2, 1.5, 1])
        logical_op = c_logic.radio(
            "Condition Logic",
            options=["AND", "OR"],
            index=0 if current_spec.logical_operator == "AND" else 1,
            horizontal=True,
        )
        missing_policy = c_missing.selectbox(
            "Missing Value Handling",
            options=["fail", "ignore"],
            format_func=lambda x: (
                "Strict: Fail if required metric is N/A"
                if x == "fail"
                else "Permissive: Ignore missing metric"
            ),
        )
        if c_reset.button("Reset to Defaults", use_container_width=True):
            st.session_state["screener_strategy"] = default_screening_strategy()
            st.session_state["extra_conditions"] = []
            st.rerun()

        tab_ratios, tab_growth, tab_meta, tab_custom = st.tabs(
            [
                "A–D: Profitability, Leverage & Valuation",
                "E–G: Growth & Market Cap",
                "H: Sector & Search",
                "Dynamic Conditions",
            ]
        )

        with tab_ratios:
            r1, r2 = st.columns(2)
            with r1:
                st.markdown("**A. ROE (%)**")
                use_roe = st.checkbox("Filter by ROE", value=True)
                roe_min_default = (
                    _find_cond("roe", "gte")
                    or ScreeningConditionSpec(metric_key="roe", operator="gte", threshold_min=15.0)
                ).threshold_min or 15.0
                roe_min = st.number_input("Minimum ROE (%)", value=float(roe_min_default), step=1.0)
                roe_max = st.number_input("Maximum ROE (%) (0 = no cap)", value=0.0, step=5.0)
                use_roe_cons = st.checkbox("Require Historical ROE Consistency", value=False)
                roe_cons_yrs = st.selectbox("ROE Consistency Period (Years)", [3, 5], index=1)
                roe_cons_min = st.number_input(
                    "Minimum ROE in each period (%)", value=15.0, step=1.0
                )

                st.markdown("**C. Debt / Equity**")
                use_de = st.checkbox("Filter by Debt / Equity", value=True)
                de_max_default = (
                    _find_cond("debt_to_equity", "lte")
                    or ScreeningConditionSpec(
                        metric_key="debt_to_equity", operator="lte", threshold_max=0.5
                    )
                ).threshold_max or 0.5
                de_max = st.number_input(
                    "Maximum Debt / Equity", min_value=0.0, value=float(de_max_default), step=0.1
                )
                allow_zero_debt = st.checkbox("Allow zero-debt companies (D/E = 0.00)", value=True)

            with r2:
                st.markdown("**B. ROCE (%)**")
                use_roce = st.checkbox("Filter by ROCE", value=True)
                roce_min_default = (
                    _find_cond("roce", "gte")
                    or ScreeningConditionSpec(metric_key="roce", operator="gte", threshold_min=15.0)
                ).threshold_min or 15.0
                roce_min = st.number_input(
                    "Minimum ROCE (%)", value=float(roce_min_default), step=1.0
                )
                roce_max = st.number_input("Maximum ROCE (%) (0 = no cap)", value=0.0, step=5.0)
                use_roce_cons = st.checkbox("Require Historical ROCE Consistency", value=False)
                roce_cons_yrs = st.selectbox("ROCE Consistency Period (Years)", [3, 5], index=1)
                roce_cons_min = st.number_input(
                    "Minimum ROCE in each period (%)", value=15.0, step=1.0
                )

                st.markdown("**D. PE Ratio**")
                use_pe = st.checkbox("Filter by PE Ratio", value=True)
                pe_min = st.number_input(
                    "Minimum PE (0 = any positive)", min_value=0.0, value=0.0, step=1.0
                )
                pe_max_default = (
                    _find_cond("pe", "lte")
                    or ScreeningConditionSpec(metric_key="pe", operator="lte", threshold_max=30.0)
                ).threshold_max or 30.0
                pe_max = st.number_input(
                    "Maximum PE", min_value=0.0, value=float(pe_max_default), step=1.0
                )
                allow_unavail_pe = st.checkbox(
                    "Allow companies with unavailable/negative-earnings PE", value=False
                )

        with tab_growth:
            g1, g2 = st.columns(2)
            with g1:
                st.markdown("**E. Sales Growth (CAGR %)**")
                use_sales_3y = st.checkbox("Filter by 3Y Sales Growth", value=False)
                sales_3y_min = st.number_input("Minimum 3Y Sales Growth (%)", value=10.0, step=1.0)
                use_sales_5y = st.checkbox("Filter by 5Y Sales Growth", value=True)
                s5_default = (
                    _find_cond("sales_cagr_5y", "gte")
                    or ScreeningConditionSpec(
                        metric_key="sales_cagr_5y", operator="gte", threshold_min=10.0
                    )
                ).threshold_min or 10.0
                sales_5y_min = st.number_input(
                    "Minimum 5Y Sales Growth (%)", value=float(s5_default), step=1.0
                )

            with g2:
                st.markdown("**F. Profit Growth (CAGR %)**")
                use_prof_3y = st.checkbox("Filter by 3Y Profit Growth", value=False)
                prof_3y_min = st.number_input("Minimum 3Y Profit Growth (%)", value=10.0, step=1.0)
                use_prof_5y = st.checkbox("Filter by 5Y Profit Growth", value=False)
                prof_5y_min = st.number_input("Minimum 5Y Profit Growth (%)", value=12.0, step=1.0)

                st.markdown(f"**G. Market Capitalization ({formula_config.currency_display})**")
                use_mcap = st.checkbox("Filter by Market Cap", value=False)
                mcap_min = st.number_input(
                    f"Min Market Cap ({formula_config.currency_display})",
                    min_value=0.0,
                    value=500.0,
                    step=500.0,
                )
                mcap_max = st.number_input(
                    f"Max Market Cap ({formula_config.currency_display}, 0 = no cap)",
                    min_value=0.0,
                    value=0.0,
                    step=1000.0,
                )

        with tab_meta:
            m1, m2 = st.columns(2)
            with m1:
                sel_sectors = st.multiselect(
                    "Sector", options=all_sectors, default=current_spec.sectors
                )
                sel_caps = st.multiselect(
                    "Market Cap Category",
                    options=all_caps,
                    default=current_spec.market_cap_categories,
                )
            with m2:
                sel_industries = st.multiselect(
                    "Industry", options=all_industries, default=current_spec.industries
                )
                search_query = st.text_input(
                    "Company Name or NSE Symbol",
                    value=current_spec.search_query,
                    placeholder="e.g. TCS, PIDILITIND, Pharma",
                )

        with tab_custom:
            st.caption("Add extra custom conditions on top of the active rules.")
            ac1, ac2, ac3, ac4 = st.columns([2, 1.2, 1.2, 1])
            new_metric = ac1.selectbox(
                "Metric",
                options=list(METRIC_LABELS.keys()),
                format_func=lambda k: METRIC_LABELS[k],
            )
            new_op = ac2.selectbox("Operator", options=["gte", "lte", "gt", "lt"])
            new_val = ac3.number_input("Threshold Value", value=10.0, step=1.0, key="custom_thresh")
            if ac4.button("Add Rule", use_container_width=True):
                st.session_state["extra_conditions"].append(
                    ScreeningConditionSpec(
                        metric_key=new_metric,  # type: ignore[arg-type]
                        operator=new_op,  # type: ignore[arg-type]
                        threshold_min=new_val if new_op in {"gte", "gt"} else None,
                        threshold_max=new_val if new_op in {"lte", "lt"} else None,
                        missing_policy=missing_policy,  # type: ignore[arg-type]
                    )
                )
            if st.session_state["extra_conditions"]:
                for idx, ec in enumerate(st.session_state["extra_conditions"]):
                    rc1, rc2 = st.columns([5, 1])
                    thresh = ec.threshold_min if ec.threshold_min is not None else ec.threshold_max
                    rc1.write(
                        f"- `{METRIC_LABELS.get(ec.metric_key, ec.metric_key)}` **{ec.operator}** `{thresh}`"
                    )
                    if rc2.button("Remove", key=f"rm_extra_{idx}"):
                        st.session_state["extra_conditions"].pop(idx)
                        st.rerun()

    # Assemble condition list from form controls
    conditions: list[ScreeningConditionSpec] = []
    if use_roe:
        if roe_max > 0:
            conditions.append(
                ScreeningConditionSpec(
                    metric_key="roe",
                    operator="between",
                    threshold_min=roe_min,
                    threshold_max=roe_max,
                    missing_policy=missing_policy,
                )  # type: ignore[arg-type]
            )
        else:
            conditions.append(
                ScreeningConditionSpec(
                    metric_key="roe",
                    operator="gte",
                    threshold_min=roe_min,
                    missing_policy=missing_policy,
                )  # type: ignore[arg-type]
            )
    if use_roe_cons:
        conditions.append(
            ScreeningConditionSpec(
                metric_key="roe_consistency",
                operator="consistent_min",
                threshold_min=roe_cons_min,
                lookback_years=roe_cons_yrs,
                missing_policy=missing_policy,  # type: ignore[arg-type]
            )
        )
    if use_roce:
        if roce_max > 0:
            conditions.append(
                ScreeningConditionSpec(
                    metric_key="roce",
                    operator="between",
                    threshold_min=roce_min,
                    threshold_max=roce_max,
                    missing_policy=missing_policy,
                )  # type: ignore[arg-type]
            )
        else:
            conditions.append(
                ScreeningConditionSpec(
                    metric_key="roce",
                    operator="gte",
                    threshold_min=roce_min,
                    missing_policy=missing_policy,
                )  # type: ignore[arg-type]
            )
    if use_roce_cons:
        conditions.append(
            ScreeningConditionSpec(
                metric_key="roce_consistency",
                operator="consistent_min",
                threshold_min=roce_cons_min,
                lookback_years=roce_cons_yrs,
                missing_policy=missing_policy,  # type: ignore[arg-type]
            )
        )
    if use_de:
        de_min_bound = 0.0 if allow_zero_debt else 0.01
        conditions.append(
            ScreeningConditionSpec(
                metric_key="debt_to_equity",
                operator="between",
                threshold_min=de_min_bound,
                threshold_max=de_max,
                missing_policy=missing_policy,  # type: ignore[arg-type]
            )
        )
    if use_pe:
        pe_policy = "ignore" if allow_unavail_pe else missing_policy
        if pe_min > 0:
            conditions.append(
                ScreeningConditionSpec(
                    metric_key="pe",
                    operator="between",
                    threshold_min=pe_min,
                    threshold_max=pe_max,
                    missing_policy=pe_policy,
                )  # type: ignore[arg-type]
            )
        else:
            conditions.append(
                ScreeningConditionSpec(
                    metric_key="pe", operator="lte", threshold_max=pe_max, missing_policy=pe_policy
                )  # type: ignore[arg-type]
            )
    if use_sales_3y:
        conditions.append(
            ScreeningConditionSpec(
                metric_key="sales_cagr_3y",
                operator="gte",
                threshold_min=sales_3y_min,
                missing_policy=missing_policy,
            )  # type: ignore[arg-type]
        )
    if use_sales_5y:
        conditions.append(
            ScreeningConditionSpec(
                metric_key="sales_cagr_5y",
                operator="gte",
                threshold_min=sales_5y_min,
                missing_policy=missing_policy,
            )  # type: ignore[arg-type]
        )
    if use_prof_3y:
        conditions.append(
            ScreeningConditionSpec(
                metric_key="profit_cagr_3y",
                operator="gte",
                threshold_min=prof_3y_min,
                missing_policy=missing_policy,
            )  # type: ignore[arg-type]
        )
    if use_prof_5y:
        conditions.append(
            ScreeningConditionSpec(
                metric_key="profit_cagr_5y",
                operator="gte",
                threshold_min=prof_5y_min,
                missing_policy=missing_policy,
            )  # type: ignore[arg-type]
        )
    if use_mcap:
        if mcap_max > 0:
            conditions.append(
                ScreeningConditionSpec(
                    metric_key="market_cap_cr",
                    operator="between",
                    threshold_min=mcap_min,
                    threshold_max=mcap_max,
                    missing_policy=missing_policy,
                )  # type: ignore[arg-type]
            )
        else:
            conditions.append(
                ScreeningConditionSpec(
                    metric_key="market_cap_cr",
                    operator="gte",
                    threshold_min=mcap_min,
                    missing_policy=missing_policy,
                )  # type: ignore[arg-type]
            )

    conditions.extend(st.session_state["extra_conditions"])

    active_strategy = ScreeningStrategySpec(
        name=current_spec.name if chosen_name == "(Custom / Active Filters)" else chosen_name,
        description=current_spec.description,
        logical_operator=logical_op,  # type: ignore[arg-type]
        conditions=conditions,
        sectors=sel_sectors,
        industries=sel_industries,
        market_cap_categories=sel_caps,
        search_query=search_query,
        formula_config=formula_config,
    )
    st.session_state["active_strategy"] = active_strategy

    # Action bar: Save strategy / Persist run snapshot
    act1, act2, act3 = st.columns([2, 1.2, 1.2])
    save_name = act1.text_input(
        "Save Strategy As",
        value=active_strategy.name,
        label_visibility="collapsed",
        placeholder="Enter strategy name to save...",
    )
    if act2.button("Save Strategy", use_container_width=True):
        if save_name.strip():
            to_save = active_strategy.model_copy(update={"name": save_name.strip()})
            save_strategy(session, to_save)
            st.success(f"Saved strategy '{to_save.name}'.")
        else:
            st.error("Please enter a valid strategy name.")
    persist_run = act3.button("Log Screening Run to DB", use_container_width=True)

    batch = execute_and_optionally_persist_screening(
        session, active_strategy, persist_run=persist_run, verified_only=verified_only
    )
    if persist_run:
        st.success(f"Logged screening run ({batch.total_evaluated} companies) to database.")

    # 3D Depth KPI bar for current screener results
    pass_pct = (batch.passed_count / max(1, batch.total_evaluated)) * 100.0
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_kpi_card("Evaluated", f"{batch.total_evaluated:,}", accent_color="#38BDF8")
    with m2:
        render_kpi_card(
            "Passed",
            f"{batch.passed_count:,}",
            f"{pass_pct:.1f}% pass rate",
            ring_pct=pass_pct,
            accent_color="#10B981",
        )
    with m3:
        render_kpi_card("Failed", f"{batch.failed_count:,}", accent_color="#FB7185")
    with m4:
        render_kpi_card(
            "Insufficient / Speed",
            f"{batch.insufficient_data_count:,}",
            f"Evaluated in {batch.elapsed_ms:.1f} ms",
            accent_color="#F59E0B",
        )

    # Filter, Sort, Search, Pagination, Exports
    rows = screening_outcomes_to_rows(batch.outcomes)
    df = pd.DataFrame(rows)

    if df.empty:
        st.info("No companies matched your sector/search filters.")
        return

    fc1, fc2, fc3, fc4 = st.columns([1.4, 1.4, 1.4, 1])
    status_filter = fc1.selectbox(
        "Status Filter",
        options=["ALL", "PASS", "FAIL", "INSUFFICIENT_DATA"],
        index=0,
    )
    sort_col = fc2.selectbox(
        "Sort By",
        options=[
            "ROE (%)",
            "ROCE (%)",
            "Market Cap (₹ Cr)",
            "PE",
            "Debt/Equity",
            "5Y Sales Growth (%)",
            "5Y Profit Growth (%)",
            "Company Name",
        ],
    )
    sort_asc = fc3.selectbox("Order", options=["Descending", "Ascending"]) == "Ascending"
    page_size = fc4.selectbox("Rows / Page", options=[15, 25, 50, 100], index=0)

    if status_filter != "ALL":
        df = df[df["Screening Status"] == status_filter]

    df = df.sort_values(by=sort_col, ascending=sort_asc, na_position="last").reset_index(drop=True)

    # Downloads (CSV & formatted Excel)
    dl1, dl2, _ = st.columns([1.2, 1.2, 3])
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    dl1.download_button(
        "Download CSV",
        data=csv_bytes,
        file_name="nse_screener_results.csv",
        mime="text/csv",
        use_container_width=True,
    )
    xlsx_bytes = export_screener_results_excel(
        df,
        strategy_name=active_strategy.name,
        formula_config=formula_config,
        summary_metadata={
            "Total Evaluated": batch.total_evaluated,
            "Passed": batch.passed_count,
            "Failed": batch.failed_count,
            "Insufficient Data": batch.insufficient_data_count,
        },
    )
    dl2.download_button(
        "Download Excel (.xlsx)",
        data=xlsx_bytes,
        file_name="nse_screener_results.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

    if df.empty:
        st.warning("No rows match the selected Status filter.")
        return

    # Pagination
    total_rows = len(df)
    total_pages = max(1, math.ceil(total_rows / page_size))
    page_num = st.number_input("Page", min_value=1, max_value=total_pages, value=1, step=1)
    start_idx = (page_num - 1) * page_size
    page_df = df.iloc[start_idx : start_idx + page_size]

    st.caption(
        f"Showing rows {start_idx + 1}–{min(start_idx + page_size, total_rows)} of {total_rows} (Page {page_num}/{total_pages})"
    )

    # Screener output table with VIEW DETAILS button per row
    hdr = st.columns([2.1, 1.1, 1.3, 1.2, 0.8, 0.8, 0.8, 0.8, 1.0, 1.0, 1.1, 1.2])
    col_names = [
        "Company",
        "Symbol",
        "Sector",
        "MCap (₹ Cr)",
        "PE",
        "ROE%",
        "ROCE%",
        "D/E",
        "5Y Sales%",
        "5Y Prof%",
        "Status",
        "Details",
    ]
    for col, title in zip(hdr, col_names, strict=True):
        col.markdown(f"**{title}**")

    def _safe_float(v: object) -> float | None:
        return None if pd.isna(v) else float(v)  # type: ignore[arg-type]

    for row_idx, row in page_df.iterrows():
        cols = st.columns([2.1, 1.1, 1.3, 1.2, 0.8, 0.8, 0.8, 0.8, 1.0, 1.0, 1.1, 1.2])
        cols[0].write(row["Company Name"])
        cols[1].write(f"`{row['NSE Symbol']}`")
        cols[2].write(row["Sector"])
        cols[3].write(format_num(_safe_float(row["Market Cap (₹ Cr)"]), decimals=0))
        cols[4].write(format_num(_safe_float(row["PE"])))
        cols[5].write(format_num(_safe_float(row["ROE (%)"])))
        cols[6].write(format_num(_safe_float(row["ROCE (%)"])))
        cols[7].write(format_num(_safe_float(row["Debt/Equity"])))
        cols[8].write(format_num(_safe_float(row["5Y Sales Growth (%)"])))
        cols[9].write(format_num(_safe_float(row["5Y Profit Growth (%)"])))
        status_str = str(row["Screening Status"])
        badge_cls = "badge-pass" if status_str == "PASS" else "badge-fail"
        cols[10].markdown(
            f'<span class="badge {badge_cls}">{status_str}</span>', unsafe_allow_html=True
        )
        if cols[11].button("VIEW DETAILS", key=f"scr_view_{row['NSE Symbol']}_{row_idx}"):
            navigate_to_company(str(row["NSE Symbol"]))
