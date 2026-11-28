"""Main Streamlit application entry point for NSE Smart Screener."""
# ruff: noqa: E402

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import streamlit as st

from core.config import FormulaConfig
from core.screening_engine import default_screening_strategy
from data.sample.demo_dataset import seed_demo_database
from database.connection import init_db, session_scope
from frontend.components.ui_helpers import load_custom_css
from frontend.pages.assistant import render_assistant
from frontend.pages.company_analysis import render_company_analysis
from frontend.pages.dashboard import render_dashboard
from frontend.pages.data_management import render_data_management
from frontend.pages.excel_comparison import render_excel_comparison
from frontend.pages.excel_import import render_excel_import
from frontend.pages.saved_screeners import render_saved_screeners
from frontend.pages.screener import render_screener
from frontend.pages.settings import render_settings

NAV_ITEMS = [
    "Dashboard",
    "Stock Screener",
    "Company Analysis",
    "Saved Screeners",
    "Excel Import",
    "Excel Comparison",
    "Data Management",
    "Smart Financial Assistant",
    "Settings",
]

_FAVICON_PATH = Path(__file__).resolve().parent / "assets" / "favicon.png"

st.set_page_config(
    page_title="NSE Smart Screener",
    page_icon=str(_FAVICON_PATH) if _FAVICON_PATH.exists() else "📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def _bootstrap_database() -> None:
    """Create tables and seed 120 demo companies once per application startup."""
    init_db()
    with session_scope() as session:
        seed_demo_database(session)


def main() -> None:
    _bootstrap_database()
    load_custom_css()

    if "active_page" not in st.session_state:
        st.session_state["active_page"] = "Dashboard"
    if "formula_config" not in st.session_state:
        st.session_state["formula_config"] = FormulaConfig()
    if "active_strategy" not in st.session_state:
        st.session_state["active_strategy"] = default_screening_strategy()

    with st.sidebar:
        st.markdown(
            '<div style="padding:0.4rem 0 0.2rem 0;">'
            '<span class="badge badge-verified">FUNDAMENTAL ANALYTICS</span>'
            '<h2 style="margin:0.45rem 0 0.1rem 0; color:#F8FAFC;">NSE Smart Screener</h2>'
            "</div>",
            unsafe_allow_html=True,
        )
        st.caption("Indian Equity Fundamental Screening & Research")
        st.divider()
        current_idx = (
            NAV_ITEMS.index(st.session_state["active_page"])
            if st.session_state["active_page"] in NAV_ITEMS
            else 0
        )
        chosen = st.radio(
            "Navigation",
            options=NAV_ITEMS,
            index=current_idx,
            label_visibility="collapsed",
        )
        if chosen != st.session_state["active_page"]:
            st.session_state["active_page"] = chosen
            st.rerun()

        st.divider()
        st.caption("Decision-support only. Not investment advice.")

    page = st.session_state["active_page"]
    formula_cfg: FormulaConfig = st.session_state["formula_config"]
    active_strategy = st.session_state["active_strategy"].model_copy(
        update={"formula_config": formula_cfg}
    )

    with session_scope() as session:
        if page == "Dashboard":
            render_dashboard(session, active_strategy)
        elif page == "Stock Screener":
            render_screener(session, formula_cfg)
        elif page == "Company Analysis":
            render_company_analysis(session, active_strategy, formula_cfg)
        elif page == "Saved Screeners":
            render_saved_screeners(session)
        elif page == "Excel Import":
            render_excel_import(session)
        elif page == "Excel Comparison":
            render_excel_comparison(session, active_strategy, formula_cfg)
        elif page == "Data Management":
            render_data_management(session)
        elif page == "Smart Financial Assistant":
            render_assistant(session, active_strategy, formula_cfg)
        elif page == "Settings":
            render_settings()


if __name__ == "__main__":
    main()
