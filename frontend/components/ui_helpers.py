"""Shared Streamlit UI helpers, CSS loader, 3D KPI cards, and provenance badges."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from core.config import DEMO_DATA_LABEL


def load_custom_css() -> None:
    """Inject institutional 3D dark-glass CSS styling once per render."""
    css_path = Path(__file__).resolve().parent.parent / "styles" / "theme.css"
    if css_path.exists():
        st.markdown(
            f"<style>{css_path.read_text(encoding='utf-8')}</style>",
            unsafe_allow_html=True,
        )


def _svg_hud_ring(pct: float, color: str = "#38BDF8") -> str:
    """Return a compact glowing SVG circular progress ring inspired by HUD telemetry."""
    clamped = max(0.0, min(100.0, float(pct)))
    radius = 20
    circumference = 2 * 3.14159265 * radius
    offset = circumference * (1.0 - clamped / 100.0)
    return (
        f'<svg class="kpi-ring" viewBox="0 0 52 52" aria-hidden="true">'
        f'<circle cx="26" cy="26" r="{radius}" fill="none" '
        f'stroke="rgba(148,163,184,0.22)" stroke-width="4.5" />'
        f'<circle cx="26" cy="26" r="{radius}" fill="none" '
        f'stroke="{color}" stroke-width="4.5" stroke-linecap="round" '
        f'stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{offset:.2f}" '
        f'transform="rotate(-90 26 26)" />'
        f'<text x="26" y="30" text-anchor="middle" fill="#F8FAFC" '
        f'font-size="10.5" font-weight="700">{clamped:.0f}%</text>'
        f"</svg>"
    )


def render_kpi_card(
    label: str,
    value: str,
    subtext: str = "",
    *,
    ring_pct: float | None = None,
    accent_color: str = "#38BDF8",
    delay_ms: int = 0,
) -> None:
    """Render a depth-layered 3D glassmorphic KPI card with optional HUD ring."""
    sub_html = f'<div class="kpi-sub">{subtext}</div>' if subtext else ""
    ring_html = _svg_hud_ring(ring_pct, color=accent_color) if ring_pct is not None else ""
    st.markdown(
        f"""
        <div class="kpi-card-wrap">
          <div class="kpi-card" style="border-top-color: {accent_color}; animation-delay: {delay_ms}ms;">
            <div class="kpi-card-row">
              <div>
                <div class="kpi-label" style="color: {accent_color};">
                  <span class="hud-live-dot" style="background: {accent_color}; color: {accent_color};"></span>
                  <span>{label}</span>
                </div>
                <div class="kpi-value">{value}</div>
                {sub_html}
              </div>
              {ring_html}
            </div>
          </div>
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
    elif verification_status == "mixed":
        st.markdown(
            f'<div class="provenance-banner" style="border-left-color:#38BDF8; '
            f"border-color:rgba(56,189,248,0.35); color:#E2E8F0; "
            f'background:linear-gradient(90deg, rgba(56,189,248,0.12) 0%, rgba(15,23,46,0.82) 100%);">'
            f"<strong>Data Provenance:</strong> {label}</div>",
            unsafe_allow_html=True,
        )
    elif verification_status in {"user_imported", "unverified"}:
        st.markdown(
            f'<span class="badge badge-verified">UNVERIFIED USER IMPORT</span> {label}',
            unsafe_allow_html=True,
        )
    elif verification_status == "unavailable":
        st.markdown(
            '<div class="provenance-banner"><strong>No Verified Financial Statements Yet:</strong> '
            "Market price & company master may be synced, while annual financial statements are N/A "
            "until official filings are imported via <em>Excel Import</em>.</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="provenance-banner"><strong>Data Notice:</strong> '
            f"{label or DEMO_DATA_LABEL} "
            "Upload verified company spreadsheets via <em>Excel Import</em> to add verified records.</div>",
            unsafe_allow_html=True,
        )


def render_database_provenance_banner(session: object, *, verified_only: bool = False) -> None:
    """Render an accurate database-wide provenance banner reflecting real vs demo coverage."""
    from backend.services.ingestion_service import get_data_quality_report

    qrep = get_data_quality_report(session)  # type: ignore[arg-type]
    total_cos = qrep["total_companies"]
    v_prices = qrep["companies_with_verified_prices"]
    v_annual = qrep["companies_with_verified_annual_financials"]
    v_qtr = qrep["companies_with_verified_quarterly_financials"]

    if verified_only:
        msg = (
            f"VERIFIED REAL DATA MODE — {total_cos:,} NSE Master companies · "
            f"{v_prices:,} Delayed Prices (Official NSE MCP) · "
            f"{v_annual:,} Verified Annual Filings · {v_qtr:,} Quarterly Filings. "
            "All DEMO and UNVERIFIED records are excluded."
        )
        render_provenance_banner("mixed", msg)
    elif v_prices > 0 or total_cos > 120 or v_annual > 0:
        msg = (
            f"Official NSE Master ({total_cos:,} companies) & Delayed Market Prices ({v_prices:,} quotes, 1–3 min delay) are active. "
            f"Verified Annual Filings: {v_annual:,} · Verified Quarterly Filings: {v_qtr:,}. "
            f"({qrep['demo_only_companies']} sample companies still include DEMO 5Y ratios for testing — "
            "check 'Verified Real Data Only' to exclude demo financials.)"
        )
        render_provenance_banner("mixed", msg)
    else:
        render_provenance_banner("demo")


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
