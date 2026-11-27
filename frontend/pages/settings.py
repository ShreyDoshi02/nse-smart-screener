"""Module 6 & 8: Financial Formula Configuration & System Settings."""

from __future__ import annotations

import streamlit as st

from core.config import FormulaConfig, get_settings


def render_settings() -> FormulaConfig:
    st.title("Settings & Financial Formula Configuration")
    st.caption(
        "Align Python calculation conventions with the mentor's Excel methodology and review runtime configuration."
    )

    cfg: FormulaConfig = st.session_state.get("formula_config", FormulaConfig())

    with st.form("formula_config_form"):
        st.markdown(
            '<div class="section-header">Financial Ratio Calculation Conventions</div>',
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        with c1:
            roe_method = st.selectbox(
                "ROE Denominator Convention",
                options=["average_equity", "closing_equity"],
                index=0 if cfg.roe_method == "average_equity" else 1,
                format_func=lambda x: (
                    "Average Shareholders' Equity ((Begin + End) / 2)"
                    if x == "average_equity"
                    else "Closing Shareholders' Equity"
                ),
            )
            roe_y1_fallback = st.checkbox(
                "Year-1 Fallback to Closing Equity when prior year equity is unavailable",
                value=cfg.roe_year1_fallback_to_closing,
            )
            consistency_rule = st.selectbox(
                "3Y / 5Y Consistency Rule",
                options=["all_years", "average", "n_minus_1"],
                index=["all_years", "average", "n_minus_1"].index(cfg.consistency_rule),
                format_func=lambda x: {
                    "all_years": "Strict: Every year in window must meet threshold",
                    "average": "Average across the window must meet threshold",
                    "n_minus_1": "At least N-1 of N years must meet threshold",
                }[x],
            )
        with c2:
            roce_method = st.selectbox(
                "ROCE Capital Employed Definition",
                options=["net_assets_then_equity_debt", "equity_plus_debt", "net_assets"],
                index=[
                    "net_assets_then_equity_debt",
                    "equity_plus_debt",
                    "net_assets",
                ].index(cfg.roce_capital_employed_method),
                format_func=lambda x: {
                    "net_assets_then_equity_debt": "Total Assets - Current Liabilities (fallback: Equity + Debt)",
                    "equity_plus_debt": "Shareholders' Equity + Total Debt",
                    "net_assets": "Total Assets - Current Liabilities only",
                }[x],
            )
            stmt_pref = st.selectbox(
                "Preferred Financial Statement Scope",
                options=["consolidated", "standalone"],
                index=0 if cfg.preferred_statement_type == "consolidated" else 1,
            )
            pe_pref = st.selectbox(
                "PE Source Preference",
                options=["calculated_then_reported", "reported_then_calculated"],
                index=0 if cfg.pe_source_preference == "calculated_then_reported" else 1,
            )

        submitted = st.form_submit_button("Apply Formula Conventions", type="primary")
        if submitted:
            new_cfg = FormulaConfig(
                roe_method=roe_method,  # type: ignore[arg-type]
                roe_year1_fallback_to_closing=roe_y1_fallback,
                roce_capital_employed_method=roce_method,  # type: ignore[arg-type]
                consistency_rule=consistency_rule,  # type: ignore[arg-type]
                preferred_statement_type=stmt_pref,  # type: ignore[arg-type]
                pe_source_preference=pe_pref,  # type: ignore[arg-type]
            )
            st.session_state["formula_config"] = new_cfg
            st.success(
                "Updated financial calculation conventions for all screening and analysis views."
            )
            cfg = new_cfg

    st.markdown('<div class="section-header">Formula Documentation</div>', unsafe_allow_html=True)
    st.markdown(
        """
- **ROE (%):** `(Net Profit / Average Shareholders' Equity) × 100` (returns `N/A` if equity ≤ 0).
- **ROCE (%):** `(EBIT / Capital Employed) × 100` (returns `N/A` if Capital Employed ≤ 0).
- **Debt / Equity:** `Total Debt / Shareholders' Equity` (`0.00` for zero debt; `N/A` if missing or equity ≤ 0).
- **PE Ratio:** `Market Price / EPS` (or `Market Cap / Net Profit`; returns `N/A` for negative/zero earnings).
- **Sales & Profit CAGR (%):** `((Ending / Beginning) ^ (1 / Years) - 1) × 100` (returns `N/A` when beginning or ending value ≤ 0).
        """
    )

    settings = get_settings()
    st.markdown(
        '<div class="section-header">Runtime Environment (Read-Only)</div>', unsafe_allow_html=True
    )
    db_display = (
        "SQLite (local dev)"
        if settings.database_url.startswith("sqlite")
        else "PostgreSQL (configured)"
    )
    st.write(f"- **Environment:** `{settings.app_env}`")
    st.write(f"- **Database Backend:** `{db_display}`")
    st.write(
        f"- **AI Provider:** `{settings.ai_provider}` (API keys are read only from environment variables)"
    )
    return cfg
