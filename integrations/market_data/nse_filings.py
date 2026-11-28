"""Official NSE Corporate Filings adapter (Quarterly Financial Results).

Source: https://www.nseindia.com/companies-listing/corporate-filings-financial-results
Uses official NSE JSON filings endpoints politely without bypassing access controls
or CAPTCHA. Figures reported by NSE in INR Lakhs are converted cleanly to INR Crores.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import httpx

NSE_FILINGS_PAGE_URL = (
    "https://www.nseindia.com/companies-listing/corporate-filings-financial-results"
)
NSE_RESULTS_COMPARISION_URL = "https://www.nseindia.com/api/results-comparision"

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
}


@dataclass(frozen=True)
class NSEQuarterlyFilingRow:
    """Single quarterly statement row parsed from official NSE corporate filings."""

    nse_symbol: str
    from_date: date | None
    to_date: date | None
    fy_label: str
    period_label: str
    revenue_cr: float | None
    net_profit_cr: float | None
    pbt_cr: float | None
    interest_cr: float | None
    eps: float | None
    source_url: str


def _parse_nse_dt(raw: str | None) -> date | None:
    if not raw or not str(raw).strip():
        return None
    for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(raw).strip(), fmt).date()
        except ValueError:
            continue
    return None


def _lakhs_to_cr(raw: Any) -> float | None:
    if raw is None or str(raw).strip() in {"", "-", "null"}:
        return None
    try:
        return round(float(raw) / 100.0, 2)
    except (TypeError, ValueError):
        return None


def _to_float(raw: Any) -> float | None:
    if raw is None or str(raw).strip() in {"", "-", "null"}:
        return None
    try:
        return round(float(raw), 2)
    except (TypeError, ValueError):
        return None


def _derive_fy_and_quarter(to_dt: date | None) -> tuple[str, str]:
    if to_dt is None:
        return "FY26", "Q_UNKNOWN"
    # Indian FY runs Apr..Mar
    fy_end_yr = to_dt.year + 1 if to_dt.month >= 4 else to_dt.year
    fy_short = f"FY{fy_end_yr % 100:02d}"
    if to_dt.month in {4, 5, 6}:
        q = "Q1"
    elif to_dt.month in {7, 8, 9}:
        q = "Q2"
    elif to_dt.month in {10, 11, 12}:
        q = "Q3"
    else:
        q = "Q4"
    return fy_short, f"{q}{fy_short}"


def fetch_nse_quarterly_results(
    symbols: list[str],
    *,
    throttle_seconds: float = 0.35,
    timeout_seconds: float = 15.0,
) -> list[NSEQuarterlyFilingRow]:
    """Politely fetch official NSE quarterly financial results for requested symbols."""
    rows: list[NSEQuarterlyFilingRow] = []
    if not symbols:
        return rows

    with httpx.Client(timeout=timeout_seconds, follow_redirects=True) as client:
        # Establish clean browser-like session cookie via official landing page
        client.get(NSE_FILINGS_PAGE_URL, headers={"User-Agent": _HEADERS["User-Agent"]})
        for raw_sym in symbols:
            sym = raw_sym.strip().upper()
            if not sym:
                continue
            try:
                resp = client.get(
                    NSE_RESULTS_COMPARISION_URL,
                    headers=_HEADERS,
                    params={"symbol": sym},
                )
                if resp.status_code != 200:
                    continue
                payload = resp.json()
                for item in payload.get("resCmpData") or []:
                    from_dt = _parse_nse_dt(item.get("re_from_dt"))
                    to_dt = _parse_nse_dt(item.get("re_to_dt"))
                    fy_lbl, q_lbl = _derive_fy_and_quarter(to_dt)
                    rows.append(
                        NSEQuarterlyFilingRow(
                            nse_symbol=sym,
                            from_date=from_dt,
                            to_date=to_dt,
                            fy_label=fy_lbl,
                            period_label=q_lbl,
                            revenue_cr=_lakhs_to_cr(item.get("re_net_sale")),
                            net_profit_cr=_lakhs_to_cr(item.get("re_net_profit")),
                            pbt_cr=_lakhs_to_cr(item.get("re_pro_loss_bef_tax")),
                            interest_cr=_lakhs_to_cr(item.get("re_int_new")),
                            eps=_to_float(item.get("re_basic_eps_for_cont_dic_opr")),
                            source_url=NSE_FILINGS_PAGE_URL,
                        )
                    )
            except Exception:
                continue
            if throttle_seconds > 0:
                time.sleep(throttle_seconds)
    return rows

