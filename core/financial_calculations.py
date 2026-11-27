"""Pure financial calculation engine for NSE Smart Screener.

All financial ratio and growth calculations live here—completely decoupled from
UI components and database models—so they can be audited and unit-tested
independently against Excel models.

Important conventions:
- Missing / unavailable values are represented strictly as ``None`` (never ``0``).
- Zero Debt is valid (Debt/Equity = 0.0) and explicitly distinguished from ``None``.
- Division by zero, non-positive equity, non-positive capital employed, and
  negative/zero earnings for PE return ``None`` with an explicit status code.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from core.config import FormulaConfig

# Conversion factors to INR Crores (1 Crore = 10,000,000 INR)
_UNIT_TO_INR_CR_FACTOR: dict[str, float] = {
    "INR_CR": 1.0,
    "CR": 1.0,
    "CRORE": 1.0,
    "CRORES": 1.0,
    "INR_LAKH": 0.01,
    "LAKH": 0.01,
    "LAKHS": 0.01,
    "INR_MILLION": 0.1,
    "MILLION": 0.1,
    "INR": 1e-7,
    "RS": 1e-7,
}


def _is_valid_number(value: Any) -> bool:
    """Return True if value is a finite real number (not None, bool, NaN, or inf)."""
    if value is None or isinstance(value, bool):
        return False
    try:
        num = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(num)


def _to_float(value: Any) -> float | None:
    """Safely convert a value to float or return None if unavailable/invalid."""
    if not _is_valid_number(value):
        return None
    return float(value)


def normalize_monetary_unit(
    value: float | int | None,
    from_unit: str,
    to_unit: str = "INR_CR",
) -> float | None:
    """Convert a monetary amount between supported Indian/standard currency units.

    Raises ValueError on unrecognized unit strings so inconsistent units are
    caught instead of silently miscalculated.
    """
    num = _to_float(value)
    if num is None:
        return None
    src = from_unit.strip().upper()
    dst = to_unit.strip().upper()
    if src not in _UNIT_TO_INR_CR_FACTOR:
        raise ValueError(f"Unsupported source monetary unit: {from_unit!r}")
    if dst not in _UNIT_TO_INR_CR_FACTOR:
        raise ValueError(f"Unsupported target monetary unit: {to_unit!r}")
    in_crores = num * _UNIT_TO_INR_CR_FACTOR[src]
    return in_crores / _UNIT_TO_INR_CR_FACTOR[dst]


@dataclass(frozen=True)
class RatioResult:
    """Structured output for a financial ratio or growth calculation."""

    value: float | None
    status: str
    is_reported: bool = False
    formula_used: str = ""
    note: str = ""


def calculate_roe(
    net_profit: float | None,
    closing_equity: float | None,
    opening_equity: float | None = None,
    *,
    method: str = "average_equity",
    fallback_to_closing: bool = True,
) -> RatioResult:
    """Calculate Return on Equity (%) = (Net Profit / Equity) * 100.

    Supports either ``average_equity`` ((opening + closing) / 2) or
    ``closing_equity``. Never divides by zero or non-positive equity.
    """
    profit = _to_float(net_profit)
    close_eq = _to_float(closing_equity)
    open_eq = _to_float(opening_equity)

    if profit is None or close_eq is None:
        return RatioResult(
            value=None,
            status="UNAVAILABLE",
            formula_used="ROE = (Net Profit / Equity) * 100",
            note="Missing Net Profit or Closing Shareholders' Equity.",
        )

    if method == "average_equity":
        if open_eq is not None:
            denominator = (open_eq + close_eq) / 2.0
            formula = "ROE = (Net Profit / Average Shareholders' Equity) * 100"
        elif fallback_to_closing:
            denominator = close_eq
            formula = "ROE = (Net Profit / Closing Equity [Year-1 fallback]) * 100"
        else:
            return RatioResult(
                value=None,
                status="UNAVAILABLE_PRIOR_EQUITY",
                formula_used="ROE = (Net Profit / Average Shareholders' Equity) * 100",
                note="Prior-year equity unavailable for Average Equity calculation.",
            )
    elif method == "closing_equity":
        denominator = close_eq
        formula = "ROE = (Net Profit / Closing Shareholders' Equity) * 100"
    else:
        raise ValueError(f"Unknown ROE calculation method: {method!r}")

    if denominator == 0.0:
        return RatioResult(
            value=None,
            status="UNDEFINED_DIV_ZERO",
            formula_used=formula,
            note="Equity denominator is zero.",
        )
    if denominator < 0.0:
        return RatioResult(
            value=None,
            status="NON_POSITIVE_EQUITY",
            formula_used=formula,
            note="Shareholders' equity is negative; ROE is not meaningful.",
        )

    return RatioResult(
        value=round((profit / denominator) * 100.0, 2),
        status="OK",
        formula_used=formula,
    )


def calculate_capital_employed(
    shareholders_equity: float | None = None,
    total_debt: float | None = None,
    total_assets: float | None = None,
    current_liabilities: float | None = None,
    *,
    method: str = "net_assets_then_equity_debt",
) -> tuple[float | None, str]:
    """Compute Capital Employed according to the selected accounting convention."""
    assets = _to_float(total_assets)
    curr_liab = _to_float(current_liabilities)
    equity = _to_float(shareholders_equity)
    debt = _to_float(total_debt)

    net_assets_available = assets is not None and curr_liab is not None
    eq_debt_available = equity is not None and debt is not None

    if method == "net_assets":
        if net_assets_available:
            return assets - curr_liab, "Total Assets - Current Liabilities"
        return None, "Total Assets - Current Liabilities (unavailable)"
    if method == "equity_plus_debt":
        if eq_debt_available:
            return equity + debt, "Shareholders' Equity + Total Debt"
        return None, "Shareholders' Equity + Total Debt (unavailable)"
    if method == "net_assets_then_equity_debt":
        if net_assets_available:
            return assets - curr_liab, "Total Assets - Current Liabilities"
        if eq_debt_available:
            return equity + debt, "Shareholders' Equity + Total Debt"
        return None, "Capital Employed (unavailable)"
    raise ValueError(f"Unknown Capital Employed method: {method!r}")


def calculate_roce(
    ebit: float | None,
    capital_employed: float | None = None,
    *,
    shareholders_equity: float | None = None,
    total_debt: float | None = None,
    total_assets: float | None = None,
    current_liabilities: float | None = None,
    capital_employed_method: str = "net_assets_then_equity_debt",
) -> RatioResult:
    """Calculate Return on Capital Employed (%) = (EBIT / Capital Employed) * 100."""
    ebit_val = _to_float(ebit)
    cap_emp = _to_float(capital_employed)
    ce_desc = "Reported Capital Employed"

    if cap_emp is None:
        cap_emp, ce_desc = calculate_capital_employed(
            shareholders_equity=shareholders_equity,
            total_debt=total_debt,
            total_assets=total_assets,
            current_liabilities=current_liabilities,
            method=capital_employed_method,
        )

    formula = f"ROCE = (EBIT / ({ce_desc})) * 100"
    if ebit_val is None or cap_emp is None:
        return RatioResult(
            value=None,
            status="UNAVAILABLE",
            formula_used=formula,
            note="Missing EBIT or Capital Employed inputs.",
        )
    if cap_emp == 0.0:
        return RatioResult(
            value=None,
            status="UNDEFINED_DIV_ZERO",
            formula_used=formula,
            note="Capital Employed is zero.",
        )
    if cap_emp < 0.0:
        return RatioResult(
            value=None,
            status="NON_POSITIVE_CAPITAL_EMPLOYED",
            formula_used=formula,
            note="Capital Employed is negative; ROCE is not meaningful.",
        )

    return RatioResult(
        value=round((ebit_val / cap_emp) * 100.0, 2),
        status="OK",
        formula_used=formula,
    )


def calculate_debt_to_equity(
    total_debt: float | None,
    shareholders_equity: float | None,
) -> RatioResult:
    """Calculate Debt/Equity = Total Debt / Shareholders' Equity.

    Zero debt returns 0.0 (status='OK'). Missing debt or non-positive equity
    returns None so missing data is never silently treated as zero debt.
    """
    debt = _to_float(total_debt)
    equity = _to_float(shareholders_equity)
    formula = "Debt/Equity = Total Debt / Shareholders' Equity"

    if debt is None or equity is None:
        return RatioResult(
            value=None,
            status="UNAVAILABLE",
            formula_used=formula,
            note="Missing Total Debt or Shareholders' Equity.",
        )
    if debt < 0.0:
        return RatioResult(
            value=None,
            status="INVALID_NEGATIVE_DEBT",
            formula_used=formula,
            note="Total Debt cannot be negative.",
        )
    if equity == 0.0:
        return RatioResult(
            value=None,
            status="UNDEFINED_DIV_ZERO",
            formula_used=formula,
            note="Shareholders' Equity is zero.",
        )
    if equity < 0.0:
        return RatioResult(
            value=None,
            status="NON_POSITIVE_EQUITY",
            formula_used=formula,
            note="Shareholders' Equity is negative; Debt/Equity is not meaningful.",
        )

    return RatioResult(
        value=round(debt / equity, 2),
        status="OK",
        formula_used=formula,
    )


def calculate_pe_ratio(
    market_price: float | None,
    eps: float | None,
    *,
    market_cap_cr: float | None = None,
    net_profit_cr: float | None = None,
) -> RatioResult:
    """Calculate PE = Market Price / EPS (or Market Cap / Net Profit fallback).

    Handles negative/zero earnings and missing market prices safely by returning
    ``None`` instead of negative or infinite PE values.
    """
    price = _to_float(market_price)
    eps_val = _to_float(eps)
    mcap = _to_float(market_cap_cr)
    profit = _to_float(net_profit_cr)

    if price is not None and eps_val is not None:
        formula = "PE = Market Price per Share / EPS"
        if price < 0.0:
            return RatioResult(
                value=None,
                status="INVALID_NEGATIVE_PRICE",
                formula_used=formula,
                note="Market price cannot be negative.",
            )
        if eps_val <= 0.0:
            return RatioResult(
                value=None,
                status="NEGATIVE_OR_ZERO_EARNINGS",
                formula_used=formula,
                note="EPS is zero or negative; PE ratio is unavailable.",
            )
        return RatioResult(value=round(price / eps_val, 2), status="OK", formula_used=formula)

    if mcap is not None and profit is not None:
        formula = "PE = Market Cap / Net Profit"
        if mcap < 0.0:
            return RatioResult(
                value=None,
                status="INVALID_NEGATIVE_MCAP",
                formula_used=formula,
                note="Market capitalization cannot be negative.",
            )
        if profit <= 0.0:
            return RatioResult(
                value=None,
                status="NEGATIVE_OR_ZERO_EARNINGS",
                formula_used=formula,
                note="Net profit is zero or negative; PE ratio is unavailable.",
            )
        return RatioResult(value=round(mcap / profit, 2), status="OK", formula_used=formula)

    return RatioResult(
        value=None,
        status="UNAVAILABLE",
        formula_used="PE = Market Price per Share / EPS",
        note="Missing market price/EPS or market cap/net profit.",
    )


def calculate_cagr(
    beginning_value: float | None,
    ending_value: float | None,
    years: int | float,
) -> RatioResult:
    """Calculate Compound Annual Growth Rate (%) = ((End / Begin)^(1 / n) - 1) * 100.

    Returns ``None`` when inputs are missing, ``years <= 0``, or either
    ``beginning_value`` or ``ending_value`` is non-positive (to avoid complex or
    misleading growth rates across loss-to-profit transitions).
    """
    begin = _to_float(beginning_value)
    end = _to_float(ending_value)
    n = _to_float(years)
    formula = "CAGR = ((Ending / Beginning) ^ (1 / Years) - 1) * 100"

    if begin is None or end is None or n is None:
        return RatioResult(
            value=None,
            status="UNAVAILABLE",
            formula_used=formula,
            note="Missing beginning value, ending value, or period length.",
        )
    if n <= 0.0:
        return RatioResult(
            value=None,
            status="INVALID_PERIOD",
            formula_used=formula,
            note="Number of compounding years must be positive.",
        )
    if begin <= 0.0 or end <= 0.0:
        return RatioResult(
            value=None,
            status="NON_POSITIVE_CAGR_BASE",
            formula_used=formula,
            note="CAGR is undefined when beginning or ending value is zero or negative.",
        )

    cagr = ((end / begin) ** (1.0 / n) - 1.0) * 100.0
    return RatioResult(value=round(cagr, 2), status="OK", formula_used=formula)


def calculate_yoy_growth(previous_value: float | None, current_value: float | None) -> float | None:
    """Calculate single-period YoY growth (%) safely; returns None if base <= 0 or missing."""
    prev = _to_float(previous_value)
    curr = _to_float(current_value)
    if prev is None or curr is None or prev <= 0.0:
        return None
    return round(((curr - prev) / prev) * 100.0, 2)


def check_consistency(
    series: list[float | None],
    *,
    min_threshold: float | None = None,
    max_threshold: float | None = None,
    lookback_years: int = 5,
    rule: str = "all_years",
) -> tuple[bool | None, str]:
    """Evaluate multi-year consistency for metrics such as ROE or ROCE.

    ``series`` should be ordered chronologically (oldest -> newest).
    Returns ``(passed_or_none, reason_note)`` where ``None`` indicates insufficient data.
    """
    if lookback_years <= 0:
        raise ValueError("lookback_years must be positive.")
    window = series[-lookback_years:] if len(series) >= lookback_years else series
    if len(window) < lookback_years:
        return None, f"Only {len(window)} of {lookback_years} required years available."
    if any(val is None for val in window):
        return None, f"Missing value(s) within {lookback_years}-year window."

    numeric = [float(val) for val in window if val is not None]

    def _meets(val: float) -> bool:
        if min_threshold is not None and val < min_threshold:
            return False
        return not (max_threshold is not None and val > max_threshold)

    if rule == "all_years":
        passed = all(_meets(v) for v in numeric)
        hits = sum(1 for v in numeric if _meets(v))
        return passed, f"{hits}/{len(numeric)} years met threshold (all required)."
    if rule == "n_minus_1":
        hits = sum(1 for v in numeric if _meets(v))
        required = max(1, len(numeric) - 1)
        return hits >= required, f"{hits}/{len(numeric)} years met threshold ({required} required)."
    if rule == "average":
        avg = sum(numeric) / len(numeric)
        return _meets(avg), f"{len(numeric)}-year average is {avg:.2f}%."
    raise ValueError(f"Unknown consistency rule: {rule!r}")


@dataclass
class YearlyFinancialInput:
    """Normalized annual financial inputs for one company and fiscal year (in INR Cr)."""

    fy_label: str
    revenue: float | None = None
    net_profit: float | None = None
    ebit: float | None = None
    total_debt: float | None = None
    shareholders_equity: float | None = None
    capital_employed: float | None = None
    total_assets: float | None = None
    current_liabilities: float | None = None
    eps: float | None = None
    reported_roe: float | None = None
    reported_roce: float | None = None
    reported_debt_to_equity: float | None = None
    reported_pe: float | None = None


@dataclass
class ComputedCompanyMetrics:
    """Aggregated multi-year metrics and latest snapshot for screening and UI display."""

    fy_labels: list[str] = field(default_factory=list)
    yearly_records: list[dict[str, Any]] = field(default_factory=list)
    latest_fy: str | None = None
    latest_roe: float | None = None
    latest_roce: float | None = None
    latest_debt_to_equity: float | None = None
    latest_pe: float | None = None
    sales_cagr_3y: float | None = None
    sales_cagr_5y: float | None = None
    profit_cagr_3y: float | None = None
    profit_cagr_5y: float | None = None
    roe_history: list[float | None] = field(default_factory=list)
    roce_history: list[float | None] = field(default_factory=list)
    sales_growth_history: list[float | None] = field(default_factory=list)
    profit_growth_history: list[float | None] = field(default_factory=list)
    calculation_notes: list[str] = field(default_factory=list)


def compute_company_five_year_metrics(
    yearly_inputs: list[YearlyFinancialInput],
    *,
    market_price: float | None = None,
    market_cap_cr: float | None = None,
    reported_pe: float | None = None,
    config: FormulaConfig | None = None,
) -> ComputedCompanyMetrics:
    """Compute yearly ratios, CAGRs, and history arrays from chronological annual records.

    ``yearly_inputs`` must be sorted oldest -> newest.
    """
    cfg = config or FormulaConfig()
    result = ComputedCompanyMetrics()
    if not yearly_inputs:
        return result

    prev_equity: float | None = None
    prev_revenue: float | None = None
    prev_profit: float | None = None

    for idx, row in enumerate(yearly_inputs):
        roe_res = calculate_roe(
            net_profit=row.net_profit,
            closing_equity=row.shareholders_equity,
            opening_equity=prev_equity,
            method=cfg.roe_method,
            fallback_to_closing=cfg.roe_year1_fallback_to_closing,
        )
        roe_val = roe_res.value
        roe_is_reported = False
        if roe_val is None and row.reported_roe is not None:
            roe_val = _to_float(row.reported_roe)
            roe_is_reported = roe_val is not None

        roce_res = calculate_roce(
            ebit=row.ebit,
            capital_employed=row.capital_employed,
            shareholders_equity=row.shareholders_equity,
            total_debt=row.total_debt,
            total_assets=row.total_assets,
            current_liabilities=row.current_liabilities,
            capital_employed_method=cfg.roce_capital_employed_method,
        )
        roce_val = roce_res.value
        roce_is_reported = False
        if roce_val is None and row.reported_roce is not None:
            roce_val = _to_float(row.reported_roce)
            roce_is_reported = roce_val is not None

        de_res = calculate_debt_to_equity(row.total_debt, row.shareholders_equity)
        de_val = de_res.value
        de_is_reported = False
        if de_val is None and row.reported_debt_to_equity is not None:
            de_val = _to_float(row.reported_debt_to_equity)
            de_is_reported = de_val is not None

        is_latest = idx == len(yearly_inputs) - 1
        row_pe_val = _to_float(row.reported_pe)
        row_pe_reported = row_pe_val is not None
        if is_latest:
            calc_pe = calculate_pe_ratio(
                market_price=market_price,
                eps=row.eps,
                market_cap_cr=market_cap_cr,
                net_profit_cr=row.net_profit,
            )
            rep_pe = _to_float(reported_pe) if reported_pe is not None else row_pe_val
            if cfg.pe_source_preference == "reported_then_calculated":
                if rep_pe is not None:
                    row_pe_val, row_pe_reported = rep_pe, True
                else:
                    row_pe_val, row_pe_reported = calc_pe.value, False
            else:
                if calc_pe.value is not None:
                    row_pe_val, row_pe_reported = calc_pe.value, False
                elif calc_pe.status == "NEGATIVE_OR_ZERO_EARNINGS":
                    row_pe_val, row_pe_reported = None, False
                elif rep_pe is not None:
                    row_pe_val, row_pe_reported = rep_pe, True

        sales_yoy = calculate_yoy_growth(prev_revenue, row.revenue)
        profit_yoy = calculate_yoy_growth(prev_profit, row.net_profit)

        result.fy_labels.append(row.fy_label)
        result.roe_history.append(roe_val)
        result.roce_history.append(roce_val)
        result.sales_growth_history.append(sales_yoy)
        result.profit_growth_history.append(profit_yoy)

        result.yearly_records.append(
            {
                "fy_label": row.fy_label,
                "revenue": _to_float(row.revenue),
                "net_profit": _to_float(row.net_profit),
                "ebit": _to_float(row.ebit),
                "roe": roe_val,
                "roe_is_reported": roe_is_reported,
                "roe_status": roe_res.status,
                "roce": roce_val,
                "roce_is_reported": roce_is_reported,
                "roce_status": roce_res.status,
                "debt": _to_float(row.total_debt),
                "equity": _to_float(row.shareholders_equity),
                "debt_to_equity": de_val,
                "de_is_reported": de_is_reported,
                "de_status": de_res.status,
                "eps": _to_float(row.eps),
                "pe": row_pe_val,
                "pe_is_reported": row_pe_reported,
                "sales_yoy_growth": sales_yoy,
                "profit_yoy_growth": profit_yoy,
            }
        )

        prev_equity = _to_float(row.shareholders_equity)
        prev_revenue = _to_float(row.revenue)
        prev_profit = _to_float(row.net_profit)

    latest = result.yearly_records[-1]
    result.latest_fy = latest["fy_label"]
    result.latest_roe = latest["roe"]
    result.latest_roce = latest["roce"]
    result.latest_debt_to_equity = latest["debt_to_equity"]
    result.latest_pe = latest["pe"]

    # 3Y CAGR uses T-3 -> T (3 compounding intervals) when >= 4 annual rows exist.
    if len(yearly_inputs) >= 4:
        cagr_s3 = calculate_cagr(yearly_inputs[-4].revenue, yearly_inputs[-1].revenue, 3)
        cagr_p3 = calculate_cagr(yearly_inputs[-4].net_profit, yearly_inputs[-1].net_profit, 3)
        result.sales_cagr_3y = cagr_s3.value
        result.profit_cagr_3y = cagr_p3.value
    elif len(yearly_inputs) == 3:
        cagr_s2 = calculate_cagr(yearly_inputs[0].revenue, yearly_inputs[-1].revenue, 2)
        cagr_p2 = calculate_cagr(yearly_inputs[0].net_profit, yearly_inputs[-1].net_profit, 2)
        result.sales_cagr_3y = cagr_s2.value
        result.profit_cagr_3y = cagr_p2.value
        result.calculation_notes.append(
            "3Y CAGR approximated across 2 compounding intervals (3 years available)."
        )

    # 5Y CAGR uses T-5 -> T (5 intervals) when >= 6 annual rows exist, or oldest -> T across 5 rows.
    if len(yearly_inputs) >= 6:
        cagr_s5 = calculate_cagr(yearly_inputs[-6].revenue, yearly_inputs[-1].revenue, 5)
        cagr_p5 = calculate_cagr(yearly_inputs[-6].net_profit, yearly_inputs[-1].net_profit, 5)
        result.sales_cagr_5y = cagr_s5.value
        result.profit_cagr_5y = cagr_p5.value
    elif len(yearly_inputs) == 5:
        cagr_s4 = calculate_cagr(yearly_inputs[0].revenue, yearly_inputs[-1].revenue, 4)
        cagr_p4 = calculate_cagr(yearly_inputs[0].net_profit, yearly_inputs[-1].net_profit, 4)
        result.sales_cagr_5y = cagr_s4.value
        result.profit_cagr_5y = cagr_p4.value
        result.calculation_notes.append(
            "5Y CAGR computed over 4 compounding intervals across 5 available annual records."
        )

    return result
