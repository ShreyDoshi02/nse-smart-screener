"""Deterministic rule-based explanation engine and AI context builder."""

from __future__ import annotations

from typing import Any

from core.financial_calculations import ComputedCompanyMetrics
from core.screening_engine import CompanyScreeningOutcome


def generate_mentor_notes(
    company_name: str,
    nse_symbol: str,
    screening_outcome: CompanyScreeningOutcome | None,
    metrics: ComputedCompanyMetrics,
    verification_status: str,
    data_label: str,
) -> dict[str, Any]:
    """Generate transparent, deterministic Mentor Notes from verified calculations.

    Never invents figures or produces stock buy/sell recommendations.
    """
    bullets_passed: list[str] = []
    bullets_failed: list[str] = []
    bullets_missing: list[str] = []

    if screening_outcome is not None:
        bullets_passed = list(screening_outcome.matched_reasons)
        bullets_failed = list(screening_outcome.failed_reasons)
        bullets_missing = list(screening_outcome.missing_reasons)
        status = screening_outcome.status
    else:
        status = "NOT_SCREENED"

    if status == "PASS":
        headline = f"{company_name} ({nse_symbol}) PASSED the active screening strategy because:"
    elif status == "INSUFFICIENT_DATA":
        headline = (
            f"{company_name} ({nse_symbol}) could not pass due to INSUFFICIENT DATA "
            "for one or more required screening rules:"
        )
    elif status == "FAIL":
        headline = f"{company_name} ({nse_symbol}) FAILED the active screening strategy because:"
    else:
        headline = f"Fundamental summary for {company_name} ({nse_symbol}):"

    trend_notes: list[str] = []
    if metrics.sales_cagr_5y is not None:
        trend_notes.append(f"Long-term revenue CAGR is {metrics.sales_cagr_5y:.2f}%.")
    elif metrics.sales_cagr_3y is not None:
        trend_notes.append(f"3-year revenue CAGR is {metrics.sales_cagr_3y:.2f}%.")
    else:
        trend_notes.append("Multi-year revenue CAGR is unavailable.")

    if metrics.profit_cagr_5y is not None:
        trend_notes.append(f"Long-term net profit CAGR is {metrics.profit_cagr_5y:.2f}%.")
    elif metrics.profit_cagr_3y is not None:
        trend_notes.append(f"3-year net profit CAGR is {metrics.profit_cagr_3y:.2f}%.")
    else:
        trend_notes.append(
            "Multi-year net profit CAGR is unavailable (missing or non-positive base)."
        )

    if metrics.latest_roe is not None:
        trend_notes.append(f"Latest ROE ({metrics.latest_fy}) is {metrics.latest_roe:.2f}%.")
    if metrics.latest_roce is not None:
        trend_notes.append(f"Latest ROCE ({metrics.latest_fy}) is {metrics.latest_roce:.2f}%.")
    if metrics.latest_debt_to_equity is not None:
        if metrics.latest_debt_to_equity == 0.0:
            trend_notes.append("Company has zero reported debt (Debt/Equity = 0.00).")
        else:
            trend_notes.append(
                f"Latest Debt/Equity ({metrics.latest_fy}) is {metrics.latest_debt_to_equity:.2f}."
            )
    else:
        trend_notes.append("Debt/Equity ratio is unavailable.")

    trend_notes.extend(metrics.calculation_notes)

    disclaimer = (
        f"Data Provenance: {verification_status.upper()}"
        + (f" — {data_label}" if data_label else "")
        + ". Educational fundamental analysis only; not investment advice."
    )

    return {
        "status": status,
        "headline": headline,
        "passed_reasons": bullets_passed,
        "failed_reasons": bullets_failed,
        "missing_reasons": bullets_missing,
        "trend_notes": trend_notes,
        "disclaimer": disclaimer,
    }


def build_assistant_context(
    company_name: str | None = None,
    nse_symbol: str | None = None,
    sector: str | None = None,
    metrics: ComputedCompanyMetrics | None = None,
    mentor_notes: dict[str, Any] | None = None,
    market_cap_cr: float | None = None,
    verification_status: str = "demo",
    data_label: str = "",
) -> dict[str, Any]:
    """Assemble strictly structured, verified application context for the AI assistant."""
    if not company_name or metrics is None:
        return {"has_company_context": False}

    return {
        "has_company_context": True,
        "company_name": company_name,
        "nse_symbol": nse_symbol,
        "sector": sector,
        "market_cap_cr": market_cap_cr,
        "latest_fy": metrics.latest_fy,
        "latest_roe": metrics.latest_roe,
        "latest_roce": metrics.latest_roce,
        "latest_debt_to_equity": metrics.latest_debt_to_equity,
        "latest_pe": metrics.latest_pe,
        "sales_cagr_3y": metrics.sales_cagr_3y,
        "sales_cagr_5y": metrics.sales_cagr_5y,
        "profit_cagr_3y": metrics.profit_cagr_3y,
        "profit_cagr_5y": metrics.profit_cagr_5y,
        "yearly_records": metrics.yearly_records[-5:],
        "mentor_notes": mentor_notes or {},
        "verification_status": verification_status,
        "data_label": data_label,
    }
