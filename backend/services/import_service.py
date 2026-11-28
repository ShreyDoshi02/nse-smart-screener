"""Excel/CSV import confirmation service and Excel-vs-Python comparison service."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.validation import ImportValidationReport, compute_file_hash
from database.models import (
    AuditLog,
    Company,
    DataQualityLog,
    DataSource,
    FinancialMetric,
    FinancialYear,
    ImportedFile,
    MarketData,
)

USER_IMPORT_SOURCE_NAME = "User Spreadsheet Upload"


def _parse_fy_end_year(fy_label: str) -> int:
    digits = "".join(ch for ch in fy_label if ch.isdigit())
    if len(digits) == 2:
        return 2000 + int(digits)
    if len(digits) == 4:
        return int(digits)
    return 2026


def commit_validated_import(
    session: Session,
    *,
    filename: str,
    file_bytes: bytes,
    column_mapping: dict[str, str | None],
    report: ImportValidationReport,
    overwrite_user_imported: bool = False,
    verification_status: str = "unverified",
    source_document_override: str | None = None,
) -> dict[str, Any]:
    """Persist validated spreadsheet rows into PostgreSQL/SQLite with provenance.

    Classification policy:
    - ``verified``: Official NSE/BSE filing or authorized verified filing upload.
    - ``unverified``: User-uploaded spreadsheet not yet independently validated.
    Never silently overwrites existing verified records.
    """
    if not report.cleaned_records:
        raise ValueError("No valid rows available to import.")

    allowed_ver_status = (
        verification_status if verification_status in {"verified", "unverified"} else "unverified"
    )
    src_name = (
        "Official NSE/BSE Filing Import"
        if allowed_ver_status == "verified"
        else USER_IMPORT_SOURCE_NAME
    )
    source = session.scalar(select(DataSource).where(DataSource.name == src_name))
    if source is None:
        source = DataSource(
            name=src_name,
            source_type="nse_bse_filing" if allowed_ver_status == "verified" else "user_import",
            is_verified=(allowed_ver_status == "verified"),
            description="Financial statements uploaded via Excel/CSV Import.",
        )
        session.add(source)
        session.flush()

    imp_file = ImportedFile(
        filename=filename,
        file_hash=compute_file_hash(file_bytes),
        file_format=Path(filename).suffix.lower().lstrip("."),
        row_count=len(report.cleaned_records),
        status="confirmed",
        column_mapping=column_mapping,
        validation_summary={
            "total_rows": report.total_rows,
            "valid_rows": report.valid_rows_count,
            "duplicates": report.duplicate_keys,
            "missing_counts": report.missing_value_counts,
        },
    )
    session.add(imp_file)
    session.flush()

    now = datetime.now(UTC)
    companies_created = 0
    metrics_inserted = 0
    metrics_updated = 0
    metrics_skipped = 0

    metric_fields = [
        ("revenue", "INR_CR"),
        ("net_profit", "INR_CR"),
        ("ebit", "INR_CR"),
        ("total_assets", "INR_CR"),
        ("total_liabilities", "INR_CR"),
        ("total_debt", "INR_CR"),
        ("shareholders_equity", "INR_CR"),
        ("capital_employed", "INR_CR"),
        ("cash_flow", "INR_CR"),
        ("eps", "INR"),
        ("reported_roe", "PCT"),
        ("reported_roce", "PCT"),
        ("reported_debt_to_equity", "RATIO"),
        ("reported_pe", "RATIO"),
        ("reported_pb", "RATIO"),
    ]

    for row in report.cleaned_records:
        sym = row["nse_symbol"] or row["company_name"].upper()[:16]
        isin_val = (row.get("isin") or "").strip().upper() or None
        company = session.scalar(select(Company).where(Company.nse_symbol == sym))
        if company is None and isin_val:
            company = session.scalar(select(Company).where(Company.isin == isin_val))
        if company is None:
            mcap = row.get("market_cap_cr")
            cap_cat = "Mid Cap"
            if mcap is not None:
                cap_cat = (
                    "Large Cap" if mcap >= 20000 else ("Mid Cap" if mcap >= 5000 else "Small Cap")
                )
            company = Company(
                nse_symbol=sym,
                previous_symbols=[],
                company_name=row["company_name"],
                isin=isin_val,
                sector=row.get("sector") or "Unclassified",
                industry=row.get("industry") or "Unclassified",
                market_cap_category=cap_cat,
                reporting_currency="INR",
                data_source=src_name,
                last_updated_at=now,
                is_active=True,
            )
            session.add(company)
            session.flush()
            companies_created += 1
        elif isin_val and not company.isin:
            company.isin = isin_val

        fy_label = row.get("fy_label") or "FY26"
        fy = session.scalar(select(FinancialYear).where(FinancialYear.fy_label == fy_label))
        if fy is None:
            fy = FinancialYear(
                fy_label=fy_label,
                fy_end_year=_parse_fy_end_year(fy_label),
            )
            session.add(fy)
            session.flush()

        stmt_type = row.get("statement_type") or "consolidated"
        stmt_period = row.get("statement_period") or "annual"
        period_lbl = row.get("period_label") or ""
        unit_val = row.get("unit") or "INR_CR"
        doc_ref = source_document_override or row.get("source_document") or filename

        # Market snapshot if market cap or price provided
        if row.get("market_cap_cr") is not None or row.get("market_price") is not None:
            existing_md = session.scalar(
                select(MarketData).where(
                    MarketData.company_id == company.id,
                    MarketData.source_id == source.id,
                    MarketData.as_of_date == now.date(),
                )
            )
            if existing_md is None:
                session.add(
                    MarketData(
                        company_id=company.id,
                        source_id=source.id,
                        as_of_date=now.date(),
                        market_cap_cr=row.get("market_cap_cr"),
                        market_price=row.get("market_price"),
                        pe_reported=row.get("reported_pe"),
                        price_status="End of Day" if allowed_ver_status == "verified" else "Cached",
                        verification_status=allowed_ver_status,
                        data_label=f"Imported from {filename} ({allowed_ver_status.upper()})",
                        market_timestamp=now,
                        retrieval_date=now,
                    )
                )

        for m_name, default_unit in metric_fields:
            val = row.get(m_name)
            if val is None:
                continue
            existing_metric = session.scalar(
                select(FinancialMetric).where(
                    FinancialMetric.company_id == company.id,
                    FinancialMetric.financial_year_id == fy.id,
                    FinancialMetric.statement_type == stmt_type,
                    FinancialMetric.statement_period == stmt_period,
                    FinancialMetric.period_label == period_lbl,
                    FinancialMetric.metric_name == m_name,
                    FinancialMetric.source_id == source.id,
                )
            )
            eff_unit = unit_val if default_unit == "INR_CR" else default_unit
            if existing_metric is None:
                session.add(
                    FinancialMetric(
                        company_id=company.id,
                        financial_year_id=fy.id,
                        source_id=source.id,
                        imported_file_id=imp_file.id,
                        statement_type=stmt_type,
                        statement_period=stmt_period,
                        period_label=period_lbl,
                        metric_name=m_name,
                        metric_value=val,
                        unit=eff_unit,
                        is_reported=True,
                        verification_status=allowed_ver_status,
                        data_label=f"{src_name}: {filename}",
                        source_document=doc_ref,
                        retrieval_date=now,
                    )
                )
                metrics_inserted += 1
            elif overwrite_user_imported and existing_metric.verification_status != "verified":
                existing_metric.metric_value = val
                existing_metric.unit = eff_unit
                existing_metric.imported_file_id = imp_file.id
                existing_metric.verification_status = allowed_ver_status
                existing_metric.source_document = doc_ref
                existing_metric.retrieval_date = now
                metrics_updated += 1
            else:
                metrics_skipped += 1

    # Log validation warnings/issues into DataQualityLog
    for issue in report.issues[:100]:
        session.add(
            DataQualityLog(
                imported_file_id=imp_file.id,
                severity=issue.severity,
                issue_type=issue.field_name,
                details={"row": issue.row_index, "message": issue.message},
                resolved=False,
            )
        )

    session.add(
        AuditLog(
            action="IMPORT_SPREADSHEET",
            entity_type="imported_file",
            entity_id=str(imp_file.id),
            details={
                "filename": filename,
                "companies_created": companies_created,
                "metrics_inserted": metrics_inserted,
                "metrics_updated": metrics_updated,
                "metrics_skipped": metrics_skipped,
            },
        )
    )
    session.commit()

    return {
        "imported_file_id": imp_file.id,
        "companies_created": companies_created,
        "metrics_inserted": metrics_inserted,
        "metrics_updated": metrics_updated,
        "metrics_skipped": metrics_skipped,
    }
