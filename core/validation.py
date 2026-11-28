"""Validation helpers for uploaded Excel/CSV files and financial records."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

ALLOWED_UPLOAD_EXTENSIONS = {".xlsx", ".xls", ".csv"}

# Canonical system field -> common column aliases in Indian equity spreadsheets
CANONICAL_FIELD_ALIASES: dict[str, list[str]] = {
    "nse_symbol": ["nse symbol", "symbol", "ticker", "nse_code", "nse code", "scrip code"],
    "company_name": ["company name", "company", "name", "scrip name", "entity"],
    "isin": ["isin", "isin number", "isin code"],
    "sector": ["sector", "broad sector"],
    "industry": ["industry", "sub sector", "sub-industry"],
    "fy_label": ["fy", "financial year", "year", "fy_label", "fiscal year", "period"],
    "statement_type": ["statement", "statement type", "scope", "consolidated/standalone"],
    "statement_period": ["statement period", "frequency", "annual/quarterly"],
    "period_label": ["period label", "quarter", "qtr"],
    "unit": ["unit", "currency unit", "units"],
    "source_document": ["source document", "filing url", "source url", "document"],
    "revenue": ["revenue", "sales", "total revenue", "revenue / sales", "turnover"],
    "net_profit": ["net profit", "pat", "profit after tax", "net income"],
    "ebit": ["ebit", "operating profit", "pbit"],
    "total_assets": ["total assets", "assets"],
    "total_liabilities": ["total liabilities", "liabilities"],
    "total_debt": ["debt", "total debt", "borrowings"],
    "shareholders_equity": ["equity", "shareholders equity", "net worth", "shareholders' equity"],
    "capital_employed": ["capital employed"],
    "cash_flow": ["cash flow", "operating cash flow", "cfo"],
    "eps": ["eps", "earnings per share"],
    "market_cap_cr": ["market cap", "market capitalization", "mcap", "market cap (cr)"],
    "market_price": ["price", "cmp", "market price", "current price", "share price"],
    "reported_roe": ["roe", "roe (%)", "return on equity"],
    "reported_roce": ["roce", "roce (%)", "return on capital employed"],
    "reported_debt_to_equity": ["debt/equity", "debt to equity", "d/e", "de ratio"],
    "reported_pe": ["pe", "p/e", "pe ratio", "p/e ratio"],
    "reported_pb": ["pb", "p/b", "pb ratio", "price to book"],
    "screening_status": ["screening status", "status", "result", "pass/fail"],
}

NUMERIC_FIELDS = {
    "revenue",
    "net_profit",
    "ebit",
    "total_assets",
    "total_liabilities",
    "total_debt",
    "shareholders_equity",
    "capital_employed",
    "cash_flow",
    "eps",
    "market_cap_cr",
    "market_price",
    "reported_roe",
    "reported_roce",
    "reported_debt_to_equity",
    "reported_pe",
    "reported_pb",
}


def validate_upload_file_metadata(
    filename: str,
    file_bytes: bytes,
    *,
    max_size_mb: int = 20,
) -> tuple[bool, str]:
    """Validate uploaded filename extension and size before parsing."""
    if not filename:
        return False, "Filename cannot be empty."
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        return (
            False,
            f"Unsupported file format {ext!r}. Allowed: {', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}.",
        )
    if len(file_bytes) == 0:
        return False, "Uploaded file is empty."
    max_bytes = max_size_mb * 1024 * 1024
    if len(file_bytes) > max_bytes:
        return False, f"File exceeds maximum allowed size of {max_size_mb} MB."
    return True, "OK"


def compute_file_hash(file_bytes: bytes) -> str:
    """Return SHA-256 hex digest for import provenance and duplicate file checks."""
    return hashlib.sha256(file_bytes).hexdigest()


def _norm_col(name: str) -> str:
    return re.sub(r"\s+", " ", str(name).strip().lower()).replace("_", " ")


def suggest_column_mapping(columns: list[str]) -> dict[str, str | None]:
    """Auto-suggest canonical field -> uploaded column name mappings."""
    norm_to_orig = {_norm_col(c): c for c in columns}
    suggestions: dict[str, str | None] = {}

    for field_name, aliases in CANONICAL_FIELD_ALIASES.items():
        matched_col: str | None = None
        for alias in aliases:
            if alias in norm_to_orig:
                matched_col = norm_to_orig[alias]
                break
        if matched_col is None:
            # Soft substring fallback
            for norm_col, orig_col in norm_to_orig.items():
                if any(alias == norm_col or alias in norm_col for alias in aliases):
                    matched_col = orig_col
                    break
        suggestions[field_name] = matched_col
    return suggestions


@dataclass
class ValidationIssue:
    """Single validation warning or error for an imported row/column."""

    row_index: int | None
    field_name: str
    severity: str  # "ERROR" | "WARNING"
    message: str


@dataclass
class ImportValidationReport:
    """Full validation output shown in preview before user confirms DB import."""

    is_valid: bool
    total_rows: int
    valid_rows_count: int
    duplicate_keys: list[str] = field(default_factory=list)
    missing_value_counts: dict[str, int] = field(default_factory=dict)
    issues: list[ValidationIssue] = field(default_factory=list)
    cleaned_records: list[dict[str, Any]] = field(default_factory=list)


def _clean_numeric(val: Any) -> tuple[float | None, bool]:
    """Parse numeric cell cleanly; returns (float_or_none, is_valid_type)."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None, True
    if isinstance(val, bool):
        return None, False
    if isinstance(val, (int, float)):
        return float(val), True
    text = str(val).strip()
    if text == "" or text.upper() in {"NA", "N/A", "NULL", "NONE", "-", "--"}:
        return None, True
    cleaned = text.replace(",", "").replace("₹", "").replace("%", "").strip()
    try:
        return float(cleaned), True
    except ValueError:
        return None, False


def validate_mapped_dataframe(
    df: pd.DataFrame,
    mapping: dict[str, str | None],
    *,
    default_fy: str = "FY25",
    default_statement_type: str = "consolidated",
    default_unit: str = "INR_CR",
) -> ImportValidationReport:
    """Validate mapped import DataFrame for required IDs, types, duplicates, and missingness."""
    issues: list[ValidationIssue] = []
    cleaned_records: list[dict[str, Any]] = []
    missing_counts: dict[str, int] = {}
    seen_keys: dict[tuple[str, str, str], int] = {}
    duplicate_keys: list[str] = []

    if not mapping.get("nse_symbol") and not mapping.get("company_name"):
        issues.append(
            ValidationIssue(
                row_index=None,
                field_name="nse_symbol",
                severity="ERROR",
                message="Map at least 'NSE Symbol' or 'Company Name' before importing.",
            )
        )
        return ImportValidationReport(
            is_valid=False,
            total_rows=len(df),
            valid_rows_count=0,
            issues=issues,
        )

    for idx, row in df.iterrows():
        row_num = int(idx) + 1 if isinstance(idx, (int, float)) else 0
        record: dict[str, Any] = {}
        row_has_error = False

        # Extract identity fields
        sym_col = mapping.get("nse_symbol")
        name_col = mapping.get("company_name")
        raw_sym = row[sym_col] if sym_col and sym_col in df.columns else None
        raw_name = row[name_col] if name_col and name_col in df.columns else None

        symbol = "" if pd.isna(raw_sym) else str(raw_sym).strip().upper()
        comp_name = "" if pd.isna(raw_name) else str(raw_name).strip()

        if not symbol and not comp_name:
            issues.append(
                ValidationIssue(
                    row_index=row_num,
                    field_name="nse_symbol",
                    severity="ERROR",
                    message="Both NSE Symbol and Company Name are missing.",
                )
            )
            row_has_error = True
        elif not symbol:
            issues.append(
                ValidationIssue(
                    row_index=row_num,
                    field_name="nse_symbol",
                    severity="WARNING",
                    message=f"Missing NSE Symbol for {comp_name}; symbol is recommended.",
                )
            )

        record["nse_symbol"] = symbol
        record["company_name"] = comp_name or symbol

        # Metadata fields
        for meta_field, default_val in [
            ("isin", ""),
            ("sector", "Unclassified"),
            ("industry", "Unclassified"),
            ("fy_label", default_fy),
            ("statement_type", default_statement_type),
            ("statement_period", "annual"),
            ("period_label", ""),
            ("unit", default_unit),
            ("source_document", ""),
        ]:
            col = mapping.get(meta_field)
            raw_val = row[col] if col and col in df.columns else None
            val_str = (
                default_val
                if raw_val is None or pd.isna(raw_val) or str(raw_val).strip() == ""
                else str(raw_val).strip()
            )
            if meta_field == "statement_type":
                val_str = val_str.lower()
                if val_str not in {"consolidated", "standalone"}:
                    val_str = default_statement_type
            elif meta_field == "statement_period":
                val_str = val_str.lower()
                if val_str not in {"annual", "quarterly"}:
                    val_str = "annual"
            elif meta_field == "isin":
                val_str = val_str.upper()
            record[meta_field] = val_str

        # Duplicate detection within file
        dup_key = (
            record["nse_symbol"] or record["company_name"],
            record["fy_label"],
            record["statement_type"],
            record["statement_period"],
            record["period_label"],
        )
        if dup_key in seen_keys:
            dup_label = " | ".join(p for p in dup_key if p)
            duplicate_keys.append(dup_label)
            issues.append(
                ValidationIssue(
                    row_index=row_num,
                    field_name="nse_symbol",
                    severity="ERROR",
                    message=f"Duplicate entry in uploaded file for {dup_label} (first seen row {seen_keys[dup_key]}).",
                )
            )
            row_has_error = True
        else:
            seen_keys[dup_key] = row_num

        # Numeric financial fields
        for num_field in NUMERIC_FIELDS:
            col = mapping.get(num_field)
            if not col or col not in df.columns:
                record[num_field] = None
                continue
            parsed, ok = _clean_numeric(row[col])
            if not ok:
                issues.append(
                    ValidationIssue(
                        row_index=row_num,
                        field_name=num_field,
                        severity="ERROR",
                        message=f"Invalid numeric value {row[col]!r} in column '{col}'.",
                    )
                )
                row_has_error = True
                record[num_field] = None
            else:
                record[num_field] = parsed
                if parsed is None:
                    missing_counts[num_field] = missing_counts.get(num_field, 0) + 1

        if not row_has_error:
            cleaned_records.append(record)

    has_blocking_error = any(i.severity == "ERROR" for i in issues)
    return ImportValidationReport(
        is_valid=not has_blocking_error and len(cleaned_records) > 0,
        total_rows=len(df),
        valid_rows_count=len(cleaned_records),
        duplicate_keys=sorted(set(duplicate_keys)),
        missing_value_counts=missing_counts,
        issues=issues,
        cleaned_records=cleaned_records,
    )
