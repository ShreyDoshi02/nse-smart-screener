"""Unit tests for stock screening engine (including Cases A–E & 2,000-row benchmark)."""

from __future__ import annotations

import pytest

from core.screening_engine import (
    CompanyScreeningInput,
    ScreeningConditionSpec,
    ScreeningStrategySpec,
    evaluate_company,
    run_screening,
)
from scripts.benchmark_screener import build_synthetic_2000


def _strategy_abcde() -> ScreeningStrategySpec:
    return ScreeningStrategySpec(
        name="Mentor Standard Test Strategy",
        logical_operator="AND",
        conditions=[
            ScreeningConditionSpec(metric_key="roe", operator="gte", threshold_min=18.0),
            ScreeningConditionSpec(metric_key="debt_to_equity", operator="lte", threshold_max=0.5),
            ScreeningConditionSpec(metric_key="pe", operator="lte", threshold_max=25.0),
            ScreeningConditionSpec(metric_key="sales_cagr_5y", operator="gte", threshold_min=10.0),
        ],
    )


def _make_company(
    symbol: str,
    *,
    roe: float | None = 22.0,
    roce: float | None = 24.0,
    de: float | None = 0.30,
    pe: float | None = 20.0,
    sales_5y: float | None = 15.0,
) -> CompanyScreeningInput:
    return CompanyScreeningInput(
        company_id=1,
        nse_symbol=symbol,
        company_name=f"{symbol} Ltd",
        sector="Chemicals",
        industry="Specialty Chemicals",
        market_cap_category="Mid Cap",
        market_cap_cr=12000.0,
        market_price=800.0,
        roe=roe,
        roce=roce,
        debt_to_equity=de,
        pe=pe,
        sales_cagr_3y=sales_5y,
        sales_cagr_5y=sales_5y,
        profit_cagr_3y=18.0,
        profit_cagr_5y=18.0,
        roe_history=[20.0, 21.0, 21.5, 22.0, 22.0],
        roce_history=[22.0, 23.0, 23.5, 24.0, 24.0],
    )


def test_screener_five_canonical_cases_a_to_e() -> None:
    strat = _strategy_abcde()

    # Company A: All rules pass -> PASS
    out_a = evaluate_company(
        _make_company("COMPA", roe=22.0, de=0.30, pe=20.0, sales_5y=15.0), strat
    )
    assert out_a.passed is True
    assert out_a.status == "PASS"

    # Company B: ROE = 12% < 18% -> FAIL
    out_b = evaluate_company(
        _make_company("COMPB", roe=12.0, de=0.30, pe=20.0, sales_5y=15.0), strat
    )
    assert out_b.passed is False
    assert out_b.status == "FAIL"
    assert any("ROE" in r for r in out_b.failed_reasons)

    # Company C: Debt/Equity = 0.80 > 0.50 -> FAIL
    out_c = evaluate_company(
        _make_company("COMPC", roe=22.0, de=0.80, pe=20.0, sales_5y=15.0), strat
    )
    assert out_c.passed is False
    assert any("Debt" in r for r in out_c.failed_reasons)

    # Company D: PE = 35 > 25 -> FAIL
    out_d = evaluate_company(
        _make_company("COMPD", roe=22.0, de=0.30, pe=35.0, sales_5y=15.0), strat
    )
    assert out_d.passed is False
    assert any("PE" in r for r in out_d.failed_reasons)

    # Company E: Sales Growth = 5% < 10% -> FAIL
    out_e = evaluate_company(
        _make_company("COMPE", roe=22.0, de=0.30, pe=20.0, sales_5y=5.0), strat
    )
    assert out_e.passed is False
    assert any("Sales Growth" in r for r in out_e.failed_reasons)


def test_screener_zero_debt_missing_and_or_logic() -> None:
    strat = _strategy_abcde()

    # Zero debt (0.0) passes max D/E <= 0.50
    zero_debt = evaluate_company(_make_company("ZEROD", de=0.0), strat)
    assert zero_debt.passed is True

    # Missing D/E (None) must NOT be treated as 0.0 -> INSUFFICIENT_DATA
    missing_debt = evaluate_company(_make_company("MISSD", de=None), strat)
    assert missing_debt.passed is False
    assert missing_debt.status == "INSUFFICIENT_DATA"

    # OR strategy passes if any one condition passes
    or_strat = strat.model_copy(update={"logical_operator": "OR"})
    or_out = evaluate_company(
        _make_company("ORCO", roe=22.0, de=1.5, pe=45.0, sales_5y=2.0), or_strat
    )
    assert or_out.passed is True


def test_screener_historical_consistency_filter() -> None:
    cons_strat = ScreeningStrategySpec(
        name="5Y ROE Consistency",
        conditions=[
            ScreeningConditionSpec(
                metric_key="roe_consistency",
                operator="consistent_min",
                threshold_min=18.0,
                lookback_years=5,
            )
        ],
    )
    comp = _make_company("CONS1")
    assert evaluate_company(comp, cons_strat).passed is True

    comp.roe_history = [20.0, 12.0, 21.0, 22.0, 23.0]
    assert evaluate_company(comp, cons_strat).passed is False


@pytest.mark.benchmark
def test_screener_performance_2000_rows_under_2_seconds() -> None:
    companies = build_synthetic_2000()
    batch = run_screening(companies, _strategy_abcde())
    assert batch.total_evaluated == 2000
    assert batch.elapsed_ms < 2000.0
