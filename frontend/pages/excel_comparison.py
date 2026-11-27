"""Module 4B: Excel-to-Python Screening & Calculation Comparison Interface."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from sqlalchemy.orm import Session

from backend.services.screener_service import (
    execute_and_optionally_persist_screening,
    list_strategies,
    strategy_model_to_spec,
)
from core.config import FormulaConfig
from core.excel_io import (
    compare_excel_vs_python,
    export_comparison_report_excel,
    read_tabular_file,
)
from core.screening_engine import (
    ScreeningStrategySpec,
    default_screening_strategy,
    screening_outcomes_to_rows,
)
from core.validation import suggest_column_mapping


def render_excel_comparison(
    session: Session,
    active_strategy: ScreeningStrategySpec,
    formula_config: FormulaConfig,
) -> None:
    st.title("Excel vs Python Comparison")
    st.caption(
        "Upload the mentor's original Excel screening workbook, run the matching rules in Python, "
        "and inspect company coverage, calculation differences, and PASS/FAIL discrepancies."
    )

    saved = list_strategies(session)
    strat_options: dict[str, ScreeningStrategySpec] = {"Active Screener Strategy": active_strategy}
    for m in saved:
        strat_options[m.name] = strategy_model_to_spec(m)
    strat_options["Default Quality & Value"] = default_screening_strategy()

    chosen_strat_name = st.selectbox(
        "Python Screening Strategy to Compare Against", options=list(strat_options.keys())
    )
    chosen_strategy = strat_options[chosen_strat_name].model_copy(
        update={"formula_config": formula_config}
    )

    uploaded = st.file_uploader(
        "Upload Mentor's Excel / CSV Output (.xlsx, .xls, .csv)",
        type=["xlsx", "xls", "csv"],
        key="compare_uploader",
    )
    if uploaded is None:
        st.info(
            "Upload an Excel or CSV file containing the mentor's screened companies and ratios."
        )
        return

    try:
        excel_df, sheets = read_tabular_file(uploaded.getvalue(), uploaded.name)
        if len(sheets) > 1 and not uploaded.name.lower().endswith(".csv"):
            sheet = st.selectbox("Excel Sheet", options=sheets, key="cmp_sheet")
            excel_df, _ = read_tabular_file(uploaded.getvalue(), uploaded.name, sheet_name=sheet)
    except Exception as exc:
        st.error(f"Could not read file: {exc}")
        return

    cols = list(excel_df.columns)
    suggestions = suggest_column_mapping(cols)

    c1, c2, c3 = st.columns(3)
    sym_default = suggestions.get("nse_symbol") or cols[0]
    excel_sym_col = c1.selectbox(
        "Excel Symbol Column",
        options=cols,
        index=cols.index(sym_default) if sym_default in cols else 0,
    )
    status_opts = ["(No status column)"] + cols
    status_sug = suggestions.get("screening_status")
    excel_status_col = c2.selectbox(
        "Excel Screening Status Column",
        options=status_opts,
        index=status_opts.index(status_sug) if status_sug in status_opts else 0,
    )
    tolerance = c3.number_input("Numeric Tolerance (±)", min_value=0.0, value=0.10, step=0.05)

    # Optional metric column mappings
    st.markdown("**Map Financial Metric Columns to Compare (optional):**")
    metric_targets = [
        ("ROE (%)", "reported_roe", "ROE (%)"),
        ("ROCE (%)", "reported_roce", "ROCE (%)"),
        ("Debt/Equity", "reported_debt_to_equity", "Debt/Equity"),
        ("PE", "reported_pe", "PE"),
        ("Market Cap (₹ Cr)", "market_cap_cr", "Market Cap (₹ Cr)"),
    ]
    metric_pairs: list[tuple[str, str, str]] = []
    m_cols = st.columns(5)
    none_opts = ["(Skip)"] + cols
    for idx, (label, alias_key, py_col) in enumerate(metric_targets):
        sug_col = suggestions.get(alias_key)
        d_idx = none_opts.index(sug_col) if sug_col in none_opts else 0
        picked = m_cols[idx].selectbox(
            label, options=none_opts, index=d_idx, key=f"cmp_{alias_key}"
        )
        if picked != "(Skip)":
            metric_pairs.append((label, picked, py_col))

    batch = execute_and_optionally_persist_screening(session, chosen_strategy, persist_run=False)
    python_df = pd.DataFrame(screening_outcomes_to_rows(batch.outcomes))

    report = compare_excel_vs_python(
        excel_df,
        python_df,
        excel_symbol_col=excel_sym_col,
        excel_status_col=None if excel_status_col == "(No status column)" else excel_status_col,
        metric_pairs=metric_pairs,
        tolerance=tolerance,
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Matched Companies", len(report.matched_symbols))
    k2.metric("Missing in Python", len(report.missing_from_python))
    k3.metric("Missing in Excel", len(report.missing_from_excel))
    k4.metric("Calculation Diffs", len(report.calculation_discrepancies))
    k5.metric("Decision Diffs", len(report.decision_discrepancies))

    report_bytes = export_comparison_report_excel(report)
    st.download_button(
        "Export Comparison Report (.xlsx)",
        data=report_bytes,
        file_name="excel_vs_python_comparison.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    t1, t2, t3, t4 = st.tabs(
        [
            "Side-by-Side Summary",
            "Decision Discrepancies",
            "Calculation Discrepancies",
            "Missing Symbols",
        ]
    )
    with t1:
        st.dataframe(report.summary_df, use_container_width=True, hide_index=True)
    with t2:
        if report.decision_discrepancies:
            st.dataframe(
                pd.DataFrame(report.decision_discrepancies),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.success("Zero PASS/FAIL decision discrepancies between Excel and Python!")
    with t3:
        if report.calculation_discrepancies:
            st.dataframe(
                pd.DataFrame(report.calculation_discrepancies),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.success("All compared financial metrics match within the configured tolerance.")
    with t4:
        mc1, mc2 = st.columns(2)
        mc1.write("**In Excel but Missing from Python DB:**")
        mc1.write(report.missing_from_python or "None")
        mc2.write("**In Python DB but Missing from Excel:**")
        mc2.write(report.missing_from_excel[:50] or "None")
