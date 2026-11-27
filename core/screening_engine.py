"""Flexible fundamental stock screening engine for NSE Smart Screener.

Designed to evaluate 2,000+ companies well under 2 seconds while producing
fully auditable per-condition PASS / FAIL / MISSING explanations.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from core.config import FormulaConfig
from core.financial_calculations import check_consistency

MetricKey = Literal[
    "roe",
    "roe_consistency",
    "roce",
    "roce_consistency",
    "debt_to_equity",
    "pe",
    "sales_cagr_3y",
    "sales_cagr_5y",
    "profit_cagr_3y",
    "profit_cagr_5y",
    "market_cap_cr",
]

OperatorType = Literal["gte", "lte", "gt", "lt", "eq", "between", "consistent_min"]

METRIC_LABELS: dict[str, str] = {
    "roe": "ROE (%)",
    "roe_consistency": "Historical ROE Consistency (%)",
    "roce": "ROCE (%)",
    "roce_consistency": "Historical ROCE Consistency (%)",
    "debt_to_equity": "Debt / Equity",
    "pe": "PE Ratio",
    "sales_cagr_3y": "3Y Sales Growth (%)",
    "sales_cagr_5y": "5Y Sales Growth (%)",
    "profit_cagr_3y": "3Y Profit Growth (%)",
    "profit_cagr_5y": "5Y Profit Growth (%)",
    "market_cap_cr": "Market Cap (₹ Cr)",
}


class ScreeningConditionSpec(BaseModel):
    """Single screening rule evaluated against a company's metrics."""

    metric_key: MetricKey
    operator: OperatorType
    threshold_min: float | None = None
    threshold_max: float | None = None
    lookback_years: int = Field(default=5, ge=1, le=10)
    missing_policy: Literal["fail", "ignore"] = "fail"
    label: str | None = None


class ScreeningStrategySpec(BaseModel):
    """Complete screening specification supporting AND / OR rule composition."""

    name: str = "Default Value & Quality Screen"
    description: str = "Quality fundamentals with reasonable valuation and low leverage."
    logical_operator: Literal["AND", "OR"] = "AND"
    conditions: list[ScreeningConditionSpec] = Field(default_factory=list)
    sectors: list[str] = Field(default_factory=list)
    industries: list[str] = Field(default_factory=list)
    market_cap_categories: list[str] = Field(default_factory=list)
    search_query: str = ""
    formula_config: FormulaConfig = Field(default_factory=FormulaConfig)


def default_screening_strategy() -> ScreeningStrategySpec:
    """Return sensible default institutional quality-value screening criteria."""
    return ScreeningStrategySpec(
        name="Mentor Quality & Value Default",
        description="ROE >= 15%, ROCE >= 15%, Debt/Equity <= 0.50, PE <= 30, 5Y Sales CAGR >= 10%.",
        logical_operator="AND",
        conditions=[
            ScreeningConditionSpec(metric_key="roe", operator="gte", threshold_min=15.0),
            ScreeningConditionSpec(metric_key="roce", operator="gte", threshold_min=15.0),
            ScreeningConditionSpec(metric_key="debt_to_equity", operator="lte", threshold_max=0.5),
            ScreeningConditionSpec(metric_key="pe", operator="lte", threshold_max=30.0),
            ScreeningConditionSpec(metric_key="sales_cagr_5y", operator="gte", threshold_min=10.0),
        ],
    )


@dataclass
class CompanyScreeningInput:
    """Flat, precomputed company snapshot fed into the screening engine."""

    company_id: int
    nse_symbol: str
    company_name: str
    sector: str
    industry: str
    market_cap_category: str
    market_cap_cr: float | None
    market_price: float | None
    roe: float | None
    roce: float | None
    debt_to_equity: float | None
    pe: float | None
    sales_cagr_3y: float | None
    sales_cagr_5y: float | None
    profit_cagr_3y: float | None
    profit_cagr_5y: float | None
    roe_history: list[float | None] = field(default_factory=list)
    roce_history: list[float | None] = field(default_factory=list)
    verification_status: str = "demo"
    data_label: str = ""
    statement_type: str = "consolidated"
    latest_fy: str | None = None


@dataclass
class ConditionOutcome:
    """Evaluation result for one condition on one company."""

    metric_key: str
    passed: bool | None  # None when unavailable
    status: Literal["PASS", "FAIL", "MISSING"]
    actual_value: float | None
    explanation: str


@dataclass
class CompanyScreeningOutcome:
    """Screening decision and full audit trail for one company."""

    company: CompanyScreeningInput
    passed: bool
    status: Literal["PASS", "FAIL", "INSUFFICIENT_DATA"]
    matched_reasons: list[str]
    failed_reasons: list[str]
    missing_reasons: list[str]
    condition_outcomes: list[ConditionOutcome]


@dataclass
class ScreeningBatchResult:
    """Batch evaluation summary across all screened companies."""

    strategy_name: str
    total_evaluated: int
    passed_count: int
    failed_count: int
    insufficient_data_count: int
    elapsed_ms: float
    outcomes: list[CompanyScreeningOutcome]


def _format_value(metric_key: str, val: float | None) -> str:
    if val is None:
        return "N/A"
    if metric_key in {
        "roe",
        "roe_consistency",
        "roce",
        "roce_consistency",
        "sales_cagr_3y",
        "sales_cagr_5y",
        "profit_cagr_3y",
        "profit_cagr_5y",
    }:
        return f"{val:.2f}%"
    if metric_key == "market_cap_cr":
        return f"₹{val:,.2f} Cr"
    return f"{val:.2f}"


def _evaluate_condition(
    item: CompanyScreeningInput,
    cond: ScreeningConditionSpec,
    consistency_rule: str,
) -> ConditionOutcome:
    label = cond.label or METRIC_LABELS.get(cond.metric_key, cond.metric_key)

    if (
        cond.metric_key in {"roe_consistency", "roce_consistency"}
        or cond.operator == "consistent_min"
    ):
        series = item.roce_history if "roce" in cond.metric_key else item.roe_history
        passed_cons, note = check_consistency(
            series,
            min_threshold=cond.threshold_min,
            max_threshold=cond.threshold_max,
            lookback_years=cond.lookback_years,
            rule=consistency_rule,
        )
        latest_val = series[-1] if series else None
        if passed_cons is None:
            return ConditionOutcome(
                metric_key=cond.metric_key,
                passed=None,
                status="MISSING",
                actual_value=latest_val,
                explanation=f"{label} ({cond.lookback_years}Y): Unavailable ({note})",
            )
        if passed_cons:
            return ConditionOutcome(
                metric_key=cond.metric_key,
                passed=True,
                status="PASS",
                actual_value=latest_val,
                explanation=(f"{label} ({cond.lookback_years}Y >= {cond.threshold_min}): {note}"),
            )
        return ConditionOutcome(
            metric_key=cond.metric_key,
            passed=False,
            status="FAIL",
            actual_value=latest_val,
            explanation=(
                f"{label} ({cond.lookback_years}Y >= {cond.threshold_min}) not met: {note}"
            ),
        )

    actual: float | None = getattr(item, cond.metric_key, None)
    if actual is None:
        return ConditionOutcome(
            metric_key=cond.metric_key,
            passed=None,
            status="MISSING",
            actual_value=None,
            explanation=f"{label} is unavailable (missing or not meaningful).",
        )

    op = cond.operator
    t_min = cond.threshold_min
    t_max = cond.threshold_max
    passed = True
    rule_desc = ""

    if op == "gte" and t_min is not None:
        passed = actual >= t_min
        rule_desc = f">= {_format_value(cond.metric_key, t_min)}"
    elif op == "gt" and t_min is not None:
        passed = actual > t_min
        rule_desc = f"> {_format_value(cond.metric_key, t_min)}"
    elif op == "lte" and t_max is not None:
        passed = actual <= t_max
        rule_desc = f"<= {_format_value(cond.metric_key, t_max)}"
    elif op == "lte" and t_min is not None:
        passed = actual <= t_min
        rule_desc = f"<= {_format_value(cond.metric_key, t_min)}"
    elif op == "lt" and t_max is not None:
        passed = actual < t_max
        rule_desc = f"< {_format_value(cond.metric_key, t_max)}"
    elif op == "lt" and t_min is not None:
        passed = actual < t_min
        rule_desc = f"< {_format_value(cond.metric_key, t_min)}"
    elif op == "eq" and t_min is not None:
        passed = abs(actual - t_min) <= 1e-6
        rule_desc = f"== {_format_value(cond.metric_key, t_min)}"
    elif op == "between":
        low_ok = True if t_min is None else actual >= t_min
        high_ok = True if t_max is None else actual <= t_max
        passed = low_ok and high_ok
        rule_desc = (
            f"between {_format_value(cond.metric_key, t_min)} "
            f"and {_format_value(cond.metric_key, t_max)}"
        )

    actual_str = _format_value(cond.metric_key, actual)
    if passed:
        return ConditionOutcome(
            metric_key=cond.metric_key,
            passed=True,
            status="PASS",
            actual_value=actual,
            explanation=f"{label} is {actual_str} (meets {rule_desc}).",
        )
    return ConditionOutcome(
        metric_key=cond.metric_key,
        passed=False,
        status="FAIL",
        actual_value=actual,
        explanation=f"{label} is {actual_str} (fails {rule_desc}).",
    )


def _matches_metadata_filters(
    item: CompanyScreeningInput,
    strategy: ScreeningStrategySpec,
) -> bool:
    if strategy.sectors and item.sector not in strategy.sectors:
        return False
    if strategy.industries and item.industry not in strategy.industries:
        return False
    if (
        strategy.market_cap_categories
        and item.market_cap_category not in strategy.market_cap_categories
    ):
        return False
    query = strategy.search_query.strip().lower()
    if query:
        haystack = f"{item.nse_symbol} {item.company_name} {item.sector} {item.industry}".lower()
        if query not in haystack:
            return False
    return True


def evaluate_company(
    item: CompanyScreeningInput,
    strategy: ScreeningStrategySpec,
) -> CompanyScreeningOutcome:
    """Evaluate a single company against all rules in ``strategy``."""
    matched: list[str] = []
    failed: list[str] = []
    missing: list[str] = []
    outcomes: list[ConditionOutcome] = []

    if not strategy.conditions:
        return CompanyScreeningOutcome(
            company=item,
            passed=True,
            status="PASS",
            matched_reasons=["No numeric screening conditions active; company included."],
            failed_reasons=[],
            missing_reasons=[],
            condition_outcomes=[],
        )

    consistency_rule = strategy.formula_config.consistency_rule
    effective_results: list[bool] = []
    had_blocking_missing = False

    for cond in strategy.conditions:
        out = _evaluate_condition(item, cond, consistency_rule)
        outcomes.append(out)
        if out.status == "PASS":
            matched.append(out.explanation)
            effective_results.append(True)
        elif out.status == "FAIL":
            failed.append(out.explanation)
            effective_results.append(False)
        else:
            missing.append(out.explanation)
            if cond.missing_policy == "fail":
                had_blocking_missing = True
                effective_results.append(False)

    if strategy.logical_operator == "AND":
        passed = False if not effective_results else all(effective_results)
        if passed:
            status: Literal["PASS", "FAIL", "INSUFFICIENT_DATA"] = "PASS"
        elif not failed and had_blocking_missing:
            status = "INSUFFICIENT_DATA"
        else:
            status = "FAIL"
    else:  # OR
        passed = any(effective_results)
        if passed:
            status = "PASS"
        elif not failed and had_blocking_missing:
            status = "INSUFFICIENT_DATA"
        else:
            status = "FAIL"

    return CompanyScreeningOutcome(
        company=item,
        passed=passed,
        status=status,
        matched_reasons=matched,
        failed_reasons=failed,
        missing_reasons=missing,
        condition_outcomes=outcomes,
    )


def run_screening(
    companies: list[CompanyScreeningInput],
    strategy: ScreeningStrategySpec,
) -> ScreeningBatchResult:
    """Evaluate a list of companies against ``strategy`` and record timing."""
    start = time.perf_counter()
    filtered = [c for c in companies if _matches_metadata_filters(c, strategy)]

    outcomes: list[CompanyScreeningOutcome] = []
    passed_count = 0
    failed_count = 0
    insufficient_count = 0

    for item in filtered:
        outcome = evaluate_company(item, strategy)
        outcomes.append(outcome)
        if outcome.status == "PASS":
            passed_count += 1
        elif outcome.status == "INSUFFICIENT_DATA":
            insufficient_count += 1
        else:
            failed_count += 1

    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return ScreeningBatchResult(
        strategy_name=strategy.name,
        total_evaluated=len(filtered),
        passed_count=passed_count,
        failed_count=failed_count,
        insufficient_data_count=insufficient_count,
        elapsed_ms=elapsed_ms,
        outcomes=outcomes,
    )


def screening_outcomes_to_rows(outcomes: list[CompanyScreeningOutcome]) -> list[dict[str, Any]]:
    """Convert screening outcomes into flat tabular dictionaries for UI & Excel export."""
    rows: list[dict[str, Any]] = []
    for out in outcomes:
        c = out.company
        rows.append(
            {
                "company_id": c.company_id,
                "Company Name": c.company_name,
                "NSE Symbol": c.nse_symbol,
                "Sector": c.sector,
                "Industry": c.industry,
                "Cap Category": c.market_cap_category,
                "Market Cap (₹ Cr)": c.market_cap_cr,
                "Price (₹)": c.market_price,
                "PE": c.pe,
                "ROE (%)": c.roe,
                "ROCE (%)": c.roce,
                "Debt/Equity": c.debt_to_equity,
                "3Y Sales Growth (%)": c.sales_cagr_3y,
                "5Y Sales Growth (%)": c.sales_cagr_5y,
                "3Y Profit Growth (%)": c.profit_cagr_3y,
                "5Y Profit Growth (%)": c.profit_cagr_5y,
                "Screening Status": out.status,
                "Latest FY": c.latest_fy or "N/A",
                "Statement": c.statement_type.title(),
                "Verification": c.verification_status.upper(),
                "Data Label": c.data_label,
                "Pass Reasons": "; ".join(out.matched_reasons),
                "Fail / Missing Reasons": "; ".join(out.failed_reasons + out.missing_reasons),
            }
        )
    return rows
