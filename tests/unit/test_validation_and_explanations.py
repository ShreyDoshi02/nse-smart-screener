"""Unit tests for Excel/CSV validation, comparison, Mentor Notes, and AI fallback."""

from __future__ import annotations

import pandas as pd

from core.config import DEMO_DATA_LABEL, AppSettings, FormulaConfig
from core.excel_io import (
    compare_excel_vs_python,
    export_comparison_report_excel,
    export_screener_results_excel,
    read_tabular_file,
)
from core.explanation_engine import build_assistant_context, generate_mentor_notes
from core.financial_calculations import ComputedCompanyMetrics
from core.screening_engine import (
    CompanyScreeningInput,
    ScreeningConditionSpec,
    ScreeningStrategySpec,
    evaluate_company,
)
from core.validation import (
    suggest_column_mapping,
    validate_mapped_dataframe,
    validate_upload_file_metadata,
)
from integrations.ai.assistant import SmartFinancialAssistant


def test_validation_detects_duplicates_invalid_types_and_missing_values() -> None:
    ok, _ = validate_upload_file_metadata("data.xlsx", b"dummy")
    assert ok is True
    bad_ext, _ = validate_upload_file_metadata("script.exe", b"mz")
    assert bad_ext is False

    df = pd.DataFrame(
        [
            {
                "NSE Symbol": "TCS",
                "Company Name": "TCS Ltd",
                "FY": "FY26",
                "Revenue": "250000",
                "Total Debt": "0",
            },
            {
                "NSE Symbol": "TCS",
                "Company Name": "TCS Ltd",
                "FY": "FY26",
                "Revenue": "250000",
                "Total Debt": "0",
            },
            {
                "NSE Symbol": "INFY",
                "Company Name": "Infosys",
                "FY": "FY26",
                "Revenue": "bad_num",
                "Total Debt": None,
            },
        ]
    )
    mapping = suggest_column_mapping(list(df.columns))
    report = validate_mapped_dataframe(df, mapping)

    assert report.is_valid is False
    assert len(report.duplicate_keys) == 1
    assert any(i.field_name == "revenue" and i.severity == "ERROR" for i in report.issues)


def test_excel_export_and_comparison_report() -> None:
    py_df = pd.DataFrame(
        [
            {"NSE Symbol": "TCS", "ROE (%)": 45.0, "Debt/Equity": 0.0, "Screening Status": "PASS"},
            {"NSE Symbol": "INFY", "ROE (%)": 30.0, "Debt/Equity": 0.1, "Screening Status": "PASS"},
            {
                "NSE Symbol": "WIPRO",
                "ROE (%)": 14.0,
                "Debt/Equity": 0.3,
                "Screening Status": "FAIL",
            },
        ]
    )
    ex_df = pd.DataFrame(
        [
            {"Symbol": "TCS", "ROE": 45.0, "D/E": 0.0, "Result": "PASS"},
            {"Symbol": "INFY", "ROE": 28.0, "D/E": 0.1, "Result": "FAIL"},
            {"Symbol": "EXTRA", "ROE": 20.0, "D/E": 0.2, "Result": "PASS"},
        ]
    )
    cmp_rep = compare_excel_vs_python(
        ex_df,
        py_df,
        excel_symbol_col="Symbol",
        excel_status_col="Result",
        metric_pairs=[("ROE (%)", "ROE", "ROE (%)")],
        tolerance=0.05,
    )
    assert cmp_rep.matched_symbols == ["INFY", "TCS"]
    assert cmp_rep.missing_from_python == ["EXTRA"]
    assert cmp_rep.missing_from_excel == ["WIPRO"]
    assert len(cmp_rep.calculation_discrepancies) == 1
    assert len(cmp_rep.decision_discrepancies) == 1

    xlsx_bytes = export_screener_results_excel(py_df, "Test Strategy", FormulaConfig())
    read_back, sheets = read_tabular_file(xlsx_bytes, "out.xlsx")
    assert "Screener Results" in sheets
    assert len(read_back) == 3

    cmp_bytes = export_comparison_report_excel(cmp_rep)
    _, cmp_sheets = read_tabular_file(cmp_bytes, "cmp.xlsx")
    assert "Summary" in cmp_sheets
    assert "Calculation Diffs" in cmp_sheets


def test_mentor_notes_and_offline_ai_assistant() -> None:
    comp = CompanyScreeningInput(
        company_id=1,
        nse_symbol="PIDILITIND",
        company_name="Pidilite Industries Sample",
        sector="Chemicals",
        industry="Adhesives",
        market_cap_category="Large Cap",
        market_cap_cr=140000.0,
        market_price=2800.0,
        roe=24.0,
        roce=30.0,
        debt_to_equity=0.02,
        pe=22.0,
        sales_cagr_3y=14.0,
        sales_cagr_5y=13.5,
        profit_cagr_3y=16.0,
        profit_cagr_5y=15.0,
        verification_status="demo",
        data_label=DEMO_DATA_LABEL,
        latest_fy="FY26",
    )
    strat = ScreeningStrategySpec(
        name="Test",
        conditions=[ScreeningConditionSpec(metric_key="roe", operator="gte", threshold_min=18.0)],
    )
    outcome = evaluate_company(comp, strat)
    metrics = ComputedCompanyMetrics(
        latest_fy="FY26",
        latest_roe=24.0,
        latest_roce=30.0,
        latest_debt_to_equity=0.02,
        latest_pe=22.0,
        sales_cagr_5y=13.5,
        profit_cagr_5y=15.0,
    )
    notes = generate_mentor_notes(
        comp.company_name, comp.nse_symbol, outcome, metrics, "demo", DEMO_DATA_LABEL
    )
    assert notes["status"] == "PASS"
    assert "PASSED" in notes["headline"]

    ctx = build_assistant_context(
        company_name=comp.company_name,
        nse_symbol=comp.nse_symbol,
        sector=comp.sector,
        metrics=metrics,
        mentor_notes=notes,
        market_cap_cr=comp.market_cap_cr,
    )
    assistant = SmartFinancialAssistant(AppSettings(AI_PROVIDER="none", AI_API_KEY=""))
    assert assistant.is_llm_configured() is False

    reply = assistant.answer("Why did this company pass and what does ROE mean?", ctx)
    assert reply.mode == "deterministic_fallback"
    assert "Pidilite" in reply.answer
    assert "ROE" in reply.answer
    assert "not investment advice" in reply.disclaimer.lower()
