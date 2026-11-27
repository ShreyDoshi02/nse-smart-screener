"""Unit tests for core financial calculations and edge cases."""

from __future__ import annotations

import pytest

from core.config import FormulaConfig
from core.financial_calculations import (
    YearlyFinancialInput,
    calculate_cagr,
    calculate_debt_to_equity,
    calculate_pe_ratio,
    calculate_roce,
    calculate_roe,
    check_consistency,
    compute_company_five_year_metrics,
    normalize_monetary_unit,
)


def test_roe_average_and_closing_equity() -> None:
    # Average equity = (100 + 140) / 2 = 120 -> 24 / 120 * 100 = 20.0%
    res_avg = calculate_roe(24.0, 140.0, 100.0, method="average_equity")
    assert res_avg.status == "OK"
    assert res_avg.value == 20.0

    # Closing equity = 24 / 140 * 100 = 17.14%
    res_close = calculate_roe(24.0, 140.0, 100.0, method="closing_equity")
    assert res_close.status == "OK"
    assert res_close.value == 17.14


def test_roe_edge_cases() -> None:
    assert calculate_roe(None, 100.0).value is None
    assert calculate_roe(20.0, 0.0).status == "UNDEFINED_DIV_ZERO"
    assert calculate_roe(20.0, -50.0).status == "NON_POSITIVE_EQUITY"
    # Year-1 fallback when opening equity is None
    res_y1 = calculate_roe(25.0, 100.0, None, method="average_equity", fallback_to_closing=True)
    assert res_y1.value == 25.0


def test_roce_calculations_and_edge_cases() -> None:
    # Net assets: 500 - 100 = 400 -> 80 / 400 * 100 = 20.0%
    res = calculate_roce(80.0, total_assets=500.0, current_liabilities=100.0)
    assert res.status == "OK"
    assert res.value == 20.0

    # Equity + Debt fallback: 300 + 100 = 400 -> 80 / 400 * 100 = 20.0%
    res_ed = calculate_roce(80.0, shareholders_equity=300.0, total_debt=100.0)
    assert res_ed.status == "OK"
    assert res_ed.value == 20.0

    assert calculate_roce(None, 200.0).value is None
    assert calculate_roce(50.0, 0.0).status == "UNDEFINED_DIV_ZERO"
    assert calculate_roce(50.0, -100.0).status == "NON_POSITIVE_CAPITAL_EMPLOYED"


def test_debt_to_equity_zero_vs_missing() -> None:
    zero_debt = calculate_debt_to_equity(0.0, 500.0)
    assert zero_debt.status == "OK"
    assert zero_debt.value == 0.0

    missing_debt = calculate_debt_to_equity(None, 500.0)
    assert missing_debt.status == "UNAVAILABLE"
    assert missing_debt.value is None

    neg_eq = calculate_debt_to_equity(100.0, -50.0)
    assert neg_eq.value is None
    assert neg_eq.status == "NON_POSITIVE_EQUITY"

    neg_debt = calculate_debt_to_equity(-10.0, 100.0)
    assert neg_debt.value is None
    assert neg_debt.status == "INVALID_NEGATIVE_DEBT"


def test_pe_ratio_handles_negative_and_missing_earnings() -> None:
    ok_pe = calculate_pe_ratio(400.0, 20.0)
    assert ok_pe.status == "OK"
    assert ok_pe.value == 20.0

    neg_eps = calculate_pe_ratio(400.0, -5.0)
    assert neg_eps.value is None
    assert neg_eps.status == "NEGATIVE_OR_ZERO_EARNINGS"

    zero_eps = calculate_pe_ratio(400.0, 0.0)
    assert zero_eps.value is None
    assert zero_eps.status == "NEGATIVE_OR_ZERO_EARNINGS"

    mcap_pe = calculate_pe_ratio(None, None, market_cap_cr=10000.0, net_profit_cr=500.0)
    assert mcap_pe.value == 20.0

    assert calculate_pe_ratio(None, 10.0).value is None


def test_cagr_positive_zero_negative_and_invalid_periods() -> None:
    # 100 -> 161.051 in 5 years = 10.00%
    res = calculate_cagr(100.0, 161.051, 5)
    assert res.status == "OK"
    assert res.value == 10.0

    assert calculate_cagr(0.0, 100.0, 5).status == "NON_POSITIVE_CAGR_BASE"
    assert calculate_cagr(-50.0, 100.0, 5).status == "NON_POSITIVE_CAGR_BASE"
    assert calculate_cagr(100.0, -20.0, 5).status == "NON_POSITIVE_CAGR_BASE"
    assert calculate_cagr(100.0, 200.0, 0).status == "INVALID_PERIOD"
    assert calculate_cagr(None, 200.0, 3).status == "UNAVAILABLE"


def test_unit_normalization() -> None:
    assert normalize_monetary_unit(500.0, "INR_LAKH", "INR_CR") == 5.0
    assert normalize_monetary_unit(None, "INR_CR", "INR_CR") is None
    with pytest.raises(ValueError):
        normalize_monetary_unit(100.0, "USD_BILLION", "INR_CR")


def test_consistency_rules() -> None:
    series = [16.0, 18.0, 14.0, 19.0, 20.0]
    assert (
        check_consistency(series, min_threshold=15.0, lookback_years=5, rule="all_years")[0]
        is False
    )
    assert (
        check_consistency(series, min_threshold=15.0, lookback_years=5, rule="n_minus_1")[0] is True
    )
    assert (
        check_consistency(series, min_threshold=15.0, lookback_years=5, rule="average")[0] is True
    )
    assert check_consistency([18.0, None, 19.0], min_threshold=15.0, lookback_years=3)[0] is None


def test_five_year_series_computation() -> None:
    inputs = [
        YearlyFinancialInput(
            "FY21",
            revenue=1000,
            net_profit=100,
            ebit=140,
            total_debt=50,
            shareholders_equity=500,
            eps=10,
        ),
        YearlyFinancialInput(
            "FY22",
            revenue=1100,
            net_profit=120,
            ebit=165,
            total_debt=40,
            shareholders_equity=580,
            eps=12,
        ),
        YearlyFinancialInput(
            "FY23",
            revenue=1210,
            net_profit=135,
            ebit=185,
            total_debt=30,
            shareholders_equity=670,
            eps=13.5,
        ),
        YearlyFinancialInput(
            "FY24",
            revenue=1331,
            net_profit=155,
            ebit=210,
            total_debt=20,
            shareholders_equity=780,
            eps=15.5,
        ),
        YearlyFinancialInput(
            "FY25",
            revenue=1464.1,
            net_profit=175,
            ebit=240,
            total_debt=0,
            shareholders_equity=900,
            eps=17.5,
        ),
        YearlyFinancialInput(
            "FY26",
            revenue=1610.51,
            net_profit=200,
            ebit=275,
            total_debt=0,
            shareholders_equity=1050,
            eps=20,
        ),
    ]
    computed = compute_company_five_year_metrics(inputs, market_price=400.0, config=FormulaConfig())
    assert computed.latest_fy == "FY26"
    assert computed.latest_debt_to_equity == 0.0
    assert computed.latest_pe == 20.0
    assert computed.sales_cagr_5y == 10.0
    assert computed.sales_cagr_3y == 10.0
