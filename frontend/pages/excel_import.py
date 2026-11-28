"""Module 4A: Excel (.xlsx, .xls) and CSV Import & Validation Workflow."""

from __future__ import annotations

import io

import pandas as pd
import streamlit as st
from sqlalchemy.orm import Session

from backend.services.import_service import commit_validated_import
from core.config import get_settings
from core.excel_io import read_tabular_file
from core.validation import (
    CANONICAL_FIELD_ALIASES,
    suggest_column_mapping,
    validate_mapped_dataframe,
    validate_upload_file_metadata,
)


def _sample_template_bytes() -> bytes:
    sample_df = pd.DataFrame(
        [
            {
                "NSE Symbol": "TCS",
                "Company Name": "Tata Consultancy Services Ltd",
                "Sector": "IT",
                "Industry": "IT Services",
                "FY": "FY26",
                "Statement": "consolidated",
                "Unit": "INR_CR",
                "Revenue": 255000,
                "Net Profit": 48500,
                "EBIT": 64000,
                "Total Debt": 0,
                "Shareholders Equity": 96000,
                "EPS": 134.1,
                "Market Cap": 1420000,
                "Market Price": 3920,
            }
        ]
    )
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        sample_df.to_excel(writer, index=False, sheet_name="Financials")
    return buf.getvalue()


def render_excel_import(session: Session) -> None:
    st.title("Excel & CSV Import")
    st.caption(
        "Upload financial data from .xlsx, .xls, or .csv spreadsheets. "
        "All records are validated, previewed, and confirmed before saving—existing records are never silently overwritten."
    )

    st.download_button(
        "Download Sample Import Template (.xlsx)",
        data=_sample_template_bytes(),
        file_name="nse_screener_import_template.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    uploaded = st.file_uploader(
        "Step 1: Upload Spreadsheet (.xlsx, .xls, .csv)",
        type=["xlsx", "xls", "csv"],
    )
    if uploaded is None:
        st.info("Upload an Excel or CSV file to inspect columns, validate types, and preview rows.")
        return

    file_bytes = uploaded.getvalue()
    settings = get_settings()
    ok, err_msg = validate_upload_file_metadata(
        uploaded.name, file_bytes, max_size_mb=settings.max_upload_size_mb
    )
    if not ok:
        st.error(err_msg)
        return

    try:
        df, sheets = read_tabular_file(file_bytes, uploaded.name)
        if len(sheets) > 1 and not uploaded.name.lower().endswith(".csv"):
            selected_sheet = st.selectbox("Select Worksheet", options=sheets)
            df, _ = read_tabular_file(file_bytes, uploaded.name, sheet_name=selected_sheet)
    except Exception as exc:
        st.error(f"Could not parse file: {exc}")
        return

    st.success(f"Loaded `{uploaded.name}`: {len(df)} rows, {len(df.columns)} columns.")
    st.markdown(
        '<div class="section-header">Step 2 & 3: Detected Columns & Mapping</div>',
        unsafe_allow_html=True,
    )

    suggestions = suggest_column_mapping(list(df.columns))
    col_options = ["(Ignore)"] + list(df.columns)

    d1, d2, d3 = st.columns(3)
    default_fy = d1.text_input("Default Fiscal Year (if column missing)", value="FY26")
    default_stmt = d2.selectbox("Default Statement Scope", options=["consolidated", "standalone"])
    default_unit = d3.selectbox("Default Monetary Unit", options=["INR_CR", "INR_LAKH", "INR"])

    mapping: dict[str, str | None] = {}
    fields = list(CANONICAL_FIELD_ALIASES.keys())
    grid_cols = st.columns(3)
    for idx, field_name in enumerate(fields):
        suggested = suggestions.get(field_name)
        default_idx = col_options.index(suggested) if suggested in col_options else 0
        with grid_cols[idx % 3]:
            picked = st.selectbox(
                f"{field_name}",
                options=col_options,
                index=default_idx,
                key=f"map_{field_name}",
            )
            mapping[field_name] = None if picked == "(Ignore)" else picked

    st.markdown(
        '<div class="section-header">Step 4–8: Validation & Data Preview</div>',
        unsafe_allow_html=True,
    )
    report = validate_mapped_dataframe(
        df,
        mapping,
        default_fy=default_fy,
        default_statement_type=default_stmt,
        default_unit=default_unit,
    )

    v1, v2, v3, v4 = st.columns(4)
    v1.metric("Total Rows", report.total_rows)
    v2.metric("Valid Rows", report.valid_rows_count)
    v3.metric("Duplicate Keys", len(report.duplicate_keys))
    v4.metric("Validation Issues", len(report.issues))

    if report.missing_value_counts:
        st.caption(
            f"Missing numeric values detected (preserved as N/A, never zero): {report.missing_value_counts}"
        )

    if report.issues:
        with st.expander(
            f"View Validation Issues ({len(report.issues)})", expanded=not report.is_valid
        ):
            st.dataframe(
                pd.DataFrame([i.__dict__ for i in report.issues]),
                use_container_width=True,
                hide_index=True,
            )

    if report.cleaned_records:
        st.subheader("Preview of Validated Records", anchor=False)
        st.dataframe(
            pd.DataFrame(report.cleaned_records).head(50), use_container_width=True, hide_index=True
        )

    st.markdown(
        '<div class="section-header">Step 9 & 10: Confirm Import</div>', unsafe_allow_html=True
    )
    ver_class = st.radio(
        "Verification Classification",
        options=["unverified", "verified"],
        index=0,
        format_func=lambda x: (
            "UNVERIFIED — User-prepared spreadsheet (excluded from Verified-Only screening)"
            if x == "unverified"
            else "VERIFIED — Official NSE/BSE filing / annual report extract"
        ),
    )
    source_doc_ref = st.text_input(
        "Official Source Document / Filing URL (recommended for VERIFIED classification)",
        placeholder="e.g. https://www.nseindia.com/companies-listing/corporate-filings-financial-results",
    )
    overwrite_existing = st.checkbox(
        "Update existing unverified records if matching company/FY/metric already exists "
        "(verified official records are never overwritten)",
        value=False,
    )
    confirm_chk = st.checkbox(
        "I have reviewed the preview and confirm importing these records into the database."
    )

    if st.button(
        "Confirm & Import to Database",
        type="primary",
        disabled=not (confirm_chk and report.valid_rows_count > 0),
    ):
        summary = commit_validated_import(
            session,
            filename=uploaded.name,
            file_bytes=file_bytes,
            column_mapping=mapping,
            report=report,
            overwrite_user_imported=overwrite_existing,
            verification_status=ver_class,
            source_document_override=source_doc_ref.strip() or None,
        )
        st.success(
            f"Import complete! Created {summary['companies_created']} companies, "
            f"inserted {summary['metrics_inserted']} metrics, "
            f"updated {summary['metrics_updated']}, skipped {summary['metrics_skipped']} existing."
        )
