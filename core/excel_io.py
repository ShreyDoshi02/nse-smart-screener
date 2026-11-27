"""Excel/CSV file reading, formatted export, and Excel-vs-Python comparison."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl.styles import Font, PatternFill

from core.config import FormulaConfig


def read_tabular_file(
    file_bytes: bytes,
    filename: str,
    *,
    sheet_name: str | int = 0,
) -> tuple[pd.DataFrame, list[str]]:
    """Parse ``.xlsx``, ``.xls``, or ``.csv`` bytes safely without executing macros.

    Returns ``(dataframe, sheet_names)``.
    """
    ext = Path(filename).suffix.lower()
    buffer = io.BytesIO(file_bytes)

    if ext == ".csv":
        df = pd.read_csv(buffer)
        return df, ["CSV"]
    if ext == ".xlsx":
        xl = pd.ExcelFile(buffer, engine="openpyxl")
        target = (
            sheet_name
            if sheet_name in xl.sheet_names or isinstance(sheet_name, int)
            else xl.sheet_names[0]
        )
        df = pd.read_excel(xl, sheet_name=target)
        return df, list(xl.sheet_names)
    if ext == ".xls":
        xl = pd.ExcelFile(buffer, engine="xlrd")
        target = (
            sheet_name
            if sheet_name in xl.sheet_names or isinstance(sheet_name, int)
            else xl.sheet_names[0]
        )
        df = pd.read_excel(xl, sheet_name=target)
        return df, list(xl.sheet_names)
    raise ValueError(f"Unsupported file extension: {ext!r}")


def _style_worksheet(ws: Any) -> None:
    header_fill = PatternFill(start_color="1B365D", end_color="1B365D", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            val_str = "" if cell.value is None else str(cell.value)
            max_len = max(max_len, len(val_str))
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 45)


def export_screener_results_excel(
    results_df: pd.DataFrame,
    strategy_name: str,
    formula_config: FormulaConfig,
    summary_metadata: dict[str, Any] | None = None,
) -> bytes:
    """Export screening results and formula provenance to a multi-sheet .xlsx buffer."""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        results_df.to_excel(writer, sheet_name="Screener Results", index=False)
        _style_worksheet(writer.sheets["Screener Results"])

        meta_rows = [
            {"Parameter": "Strategy Name", "Value": strategy_name},
            {"Parameter": "ROE Convention", "Value": formula_config.roe_method},
            {
                "Parameter": "ROCE Capital Employed",
                "Value": formula_config.roce_capital_employed_method,
            },
            {"Parameter": "Consistency Rule", "Value": formula_config.consistency_rule},
            {"Parameter": "Statement Scope", "Value": formula_config.preferred_statement_type},
            {"Parameter": "Currency Unit", "Value": formula_config.currency_display},
        ]
        if summary_metadata:
            for k, v in summary_metadata.items():
                meta_rows.append({"Parameter": str(k), "Value": str(v)})

        pd.DataFrame(meta_rows).to_excel(writer, sheet_name="Rules & Provenance", index=False)
        _style_worksheet(writer.sheets["Rules & Provenance"])

    return output.getvalue()


@dataclass
class ComparisonReport:
    """Structured result comparing mentor's Excel screening output vs Python engine."""

    matched_symbols: list[str] = field(default_factory=list)
    missing_from_python: list[str] = field(default_factory=list)
    missing_from_excel: list[str] = field(default_factory=list)
    calculation_discrepancies: list[dict[str, Any]] = field(default_factory=list)
    decision_discrepancies: list[dict[str, Any]] = field(default_factory=list)
    summary_df: pd.DataFrame = field(default_factory=pd.DataFrame)


def _normalize_status(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "UNKNOWN"
    txt = str(val).strip().upper()
    if txt in {"PASS", "PASSED", "YES", "TRUE", "1", "QUALIFIED"}:
        return "PASS"
    if txt in {"FAIL", "FAILED", "NO", "FALSE", "0", "REJECTED"}:
        return "FAIL"
    return txt


def compare_excel_vs_python(
    excel_df: pd.DataFrame,
    python_df: pd.DataFrame,
    *,
    excel_symbol_col: str,
    python_symbol_col: str = "NSE Symbol",
    excel_status_col: str | None = None,
    python_status_col: str = "Screening Status",
    metric_pairs: list[tuple[str, str, str]] | None = None,
    tolerance: float = 0.05,
) -> ComparisonReport:
    """Compare uploaded Excel output against Python screening results.

    ``metric_pairs`` is a list of ``(label, excel_col, python_col)``.
    """
    ex = excel_df.copy()
    py = python_df.copy()

    ex["_sym_key"] = ex[excel_symbol_col].astype(str).str.strip().str.upper()
    py["_sym_key"] = py[python_symbol_col].astype(str).str.strip().str.upper()

    ex = ex[ex["_sym_key"].ne("") & ex["_sym_key"].ne("NAN")]
    py = py[py["_sym_key"].ne("") & py["_sym_key"].ne("NAN")]

    ex_map = ex.drop_duplicates("_sym_key").set_index("_sym_key").to_dict(orient="index")
    py_map = py.drop_duplicates("_sym_key").set_index("_sym_key").to_dict(orient="index")

    ex_syms = set(ex_map.keys())
    py_syms = set(py_map.keys())

    matched = sorted(ex_syms & py_syms)
    missing_from_py = sorted(ex_syms - py_syms)
    missing_from_ex = sorted(py_syms - ex_syms)

    calc_diffs: list[dict[str, Any]] = []
    decision_diffs: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []

    for sym in sorted(ex_syms | py_syms):
        in_ex = sym in ex_map
        in_py = sym in py_map
        ex_row = ex_map.get(sym, {})
        py_row = py_map.get(sym, {})

        ex_status = (
            _normalize_status(ex_row.get(excel_status_col))
            if (in_ex and excel_status_col)
            else "N/A"
        )
        py_status = _normalize_status(py_row.get(python_status_col)) if in_py else "MISSING"

        decision_match = True
        if in_ex and in_py and excel_status_col:
            decision_match = ex_status == py_status
            if not decision_match:
                decision_diffs.append(
                    {
                        "NSE Symbol": sym,
                        "Excel Decision": ex_status,
                        "Python Decision": py_status,
                        "Python Reasons": py_row.get("Fail / Missing Reasons")
                        or py_row.get("Pass Reasons")
                        or "",
                    }
                )

        row_diff_notes: list[str] = []
        if in_ex and in_py and metric_pairs:
            for label, ex_col, py_col in metric_pairs:
                if ex_col not in ex_row or py_col not in py_row:
                    continue
                v_ex = pd.to_numeric(ex_row.get(ex_col), errors="coerce")
                v_py = pd.to_numeric(py_row.get(py_col), errors="coerce")
                ex_na = pd.isna(v_ex)
                py_na = pd.isna(v_py)
                if ex_na and py_na:
                    continue
                if ex_na != py_na or abs(float(v_ex) - float(v_py)) > tolerance:
                    diff = None if (ex_na or py_na) else round(float(v_py) - float(v_ex), 4)
                    calc_diffs.append(
                        {
                            "NSE Symbol": sym,
                            "Metric": label,
                            "Excel Value": None if ex_na else round(float(v_ex), 4),
                            "Python Value": None if py_na else round(float(v_py), 4),
                            "Difference (Py - Ex)": diff,
                        }
                    )
                    row_diff_notes.append(f"{label}: Ex={v_ex} vs Py={v_py}")

        summary_rows.append(
            {
                "NSE Symbol": sym,
                "In Excel": in_ex,
                "In Python": in_py,
                "Excel Decision": ex_status,
                "Python Decision": py_status,
                "Decision Match": decision_match if (in_ex and in_py) else False,
                "Metric Discrepancies": "; ".join(row_diff_notes) if row_diff_notes else "None",
            }
        )

    return ComparisonReport(
        matched_symbols=matched,
        missing_from_python=missing_from_py,
        missing_from_excel=missing_from_ex,
        calculation_discrepancies=calc_diffs,
        decision_discrepancies=decision_diffs,
        summary_df=pd.DataFrame(summary_rows),
    )


def export_comparison_report_excel(report: ComparisonReport) -> bytes:
    """Export full Excel-vs-Python comparison findings into a multi-sheet .xlsx."""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        summary_stats = pd.DataFrame(
            [
                {"Check": "Matched Companies", "Count": len(report.matched_symbols)},
                {"Check": "Missing from Python Output", "Count": len(report.missing_from_python)},
                {"Check": "Missing from Excel Output", "Count": len(report.missing_from_excel)},
                {
                    "Check": "Calculation Discrepancies",
                    "Count": len(report.calculation_discrepancies),
                },
                {
                    "Check": "Screening Decision Discrepancies",
                    "Count": len(report.decision_discrepancies),
                },
            ]
        )
        summary_stats.to_excel(writer, sheet_name="Summary", index=False)
        _style_worksheet(writer.sheets["Summary"])

        if not report.summary_df.empty:
            report.summary_df.to_excel(writer, sheet_name="Company Comparison", index=False)
            _style_worksheet(writer.sheets["Company Comparison"])

        if report.calculation_discrepancies:
            pd.DataFrame(report.calculation_discrepancies).to_excel(
                writer, sheet_name="Calculation Diffs", index=False
            )
            _style_worksheet(writer.sheets["Calculation Diffs"])

        if report.decision_discrepancies:
            pd.DataFrame(report.decision_discrepancies).to_excel(
                writer, sheet_name="Decision Diffs", index=False
            )
            _style_worksheet(writer.sheets["Decision Diffs"])

    return output.getvalue()
