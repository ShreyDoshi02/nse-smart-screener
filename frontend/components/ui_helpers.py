"""Shared Streamlit UI helpers, CSS loader, KPI cards, and provenance badges."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from core.config import DEMO_DATA_LABEL


def load_custom_css() -> None:
    """Inject institutional CSS styling once per render."""
    css_path = Path(__file__).resolve().parent.parent / "styles" / "theme.css"
    if css_path.exists():
        st.markdown(
            f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True
        )


def render_kpi_card(label: str, value: str, subtext: str = "") -> None:
    """Render a clean institutional KPI card."""
    sub_html = f'<div class="kpi-sub">{subtext}</div>' if subtext else ""
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_provenance_banner(verification_status: str = "demo", label: str = "") -> None:
    """Display clear data provenance notice so demo data is never confused with verified market data."""
    if verification_status == "verified":
        st.markdown(
            f'<span class="badge badge-verified">VERIFIED DATA</span> {label}',
            unsafe_allow_html=True,
        )
    elif verification_status == "user_imported":
        st.markdown(
            f'<span class="badge badge-verified">USER IMPORTED DATA</span> {label}',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="provenance-banner"><strong>Data Notice:</strong> '
            f"{label or DEMO_DATA_LABEL} "
            "Upload verified company spreadsheets via <em>Excel Import</em> to add verified records.</div>",
            unsafe_allow_html=True,
        )


def format_num(val: float | None, suffix: str = "", prefix: str = "", decimals: int = 2) -> str:
    """Format optional numeric value cleanly, showing N/A when unavailable."""
    if val is None:
        return "N/A"
    return f"{prefix}{val:,.{decimals}f}{suffix}"


def navigate_to_company(nse_symbol: str) -> None:
    """Navigate directly to Company Analysis for the selected NSE symbol."""
    st.session_state["selected_symbol"] = nse_symbol
    st.session_state["active_page"] = "Company Analysis"
    st.rerun()
