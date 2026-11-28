"""Module 5: Financial Data Management, Zero-Cost Sync, Quality Report & Provenance."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from backend.services.ingestion_service import (
    get_data_quality_report,
    sync_nse_company_master,
    sync_nse_mcp_historical_prices,
    sync_nse_mcp_market_prices,
    sync_nse_quarterly_filings,
)
from core.local_scheduler import get_local_schedule_status
from data.sample.demo_dataset import seed_demo_database
from database.models import (
    AuditLog,
    Company,
    DataQualityLog,
    DataSource,
    FinancialMetric,
    ImportedFile,
    IngestionJob,
)
from frontend.components.ui_helpers import render_database_provenance_banner
from integrations.market_data.base import list_registered_providers


def render_data_management(session: Session) -> None:
    st.title("Financial Data Management & Provenance")
    st.caption(
        "Permanent zero-cost market data integration, strict verification classification, "
        "coverage diagnostics, and provenance audit logs."
    )
    render_database_provenance_banner(session)

    # 1. Zero-Cost Official NSE Data Sync Controls
    st.markdown(
        '<div class="section-header">Free Official NSE Market Data Sync (₹0 Cost)</div>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Sources: Official NSE EQUITY_L.csv (2,600+ listed symbols & ISINs) and Official NSE "
        "Market Data MCP (Delayed 1–3 min quotes & EOD Bhavcopy OHLCV). Never uses paid APIs."
    )
    s1, s2, s3 = st.columns(3)
    with s1:
        if st.button("Sync NSE Company Master (1,000+)", use_container_width=True):
            with st.spinner("Downloading official NSE EQUITY_L.csv..."):
                try:
                    res = sync_nse_company_master(session)
                    st.success(
                        f"Master synced: {res['processed']} listed NSE equities "
                        f"({res['inserted']} added, {res['updated']} updated)."
                    )
                except Exception as exc:
                    st.error(f"NSE Master sync failed (existing data retained): {exc}")
    with s2:
        if st.button("Sync All Delayed Prices (NSE MCP)", use_container_width=True):
            with st.spinner("Fetching all NSE delayed quotes from Official NSE MCP (throttled)..."):
                try:
                    res = sync_nse_mcp_market_prices(session, max_companies=None)
                    st.success(
                        f"Delayed quotes updated: {res['processed']} fetched "
                        f"({res['inserted']} new, {res['updated']} updated). Status: Delayed (1–3 min)."
                    )
                except Exception as exc:
                    st.error(f"NSE MCP quote sync failed (last verified prices retained): {exc}")
    with s3:
        hist_syms_raw = st.text_input(
            "Symbols for EOD History & Filings (comma-separated)",
            value="TCS,INFY,RELIANCE,HDFCBANK,PIDILITIND",
            label_visibility="collapsed",
        )
        c3a, c3b = st.columns(2)
        if c3a.button("Sync Bhavcopy EOD", use_container_width=True):
            syms = [s.strip().upper() for s in hist_syms_raw.split(",") if s.strip()]
            if syms:
                with st.spinner(f"Fetching EOD OHLCV history for {len(syms)} symbols..."):
                    try:
                        res = sync_nse_mcp_historical_prices(session, symbols=syms, months=3)
                        st.success(
                            f"Historical OHLCV synced: {res['inserted_bars']} new daily bars "
                            f"across {len(syms)} symbols."
                        )
                    except Exception as exc:
                        st.error(f"Bhavcopy history sync failed: {exc}")
        if c3b.button("Sync NSE Filings", use_container_width=True):
            syms = [s.strip().upper() for s in hist_syms_raw.split(",") if s.strip()]
            if syms:
                with st.spinner(
                    f"Fetching official NSE quarterly filings for {len(syms)} symbols..."
                ):
                    try:
                        res = sync_nse_quarterly_filings(session, symbols=syms)
                        st.success(
                            f"NSE Filings synced: {res['inserted_metrics']} inserted, "
                            f"{res['updated_metrics']} updated."
                        )
                    except Exception as exc:
                        st.error(f"Official NSE filings sync failed: {exc}")

    # 2. Strict Zero-Hallucination Data-Quality Report & Coverage Matrix
    st.markdown(
        '<div class="section-header">Strict Data-Quality & Coverage Report</div>',
        unsafe_allow_html=True,
    )
    qrep = get_data_quality_report(session)
    q_c1, q_c2, q_c3, q_c4 = st.columns(4)
    q_c1.metric("Total Companies (Master)", f"{qrep['total_companies']:,}")
    q_c2.metric("Verified Market Prices", f"{qrep['companies_with_verified_prices']:,}")
    q_c3.metric("Verified Annual Filings", f"{qrep['companies_with_verified_annual_financials']:,}")
    q_c4.metric("Complete 5Y Verified", f"{qrep['companies_with_complete_5y_verified']:,}")

    q_c5, q_c6, q_c7, q_c8 = st.columns(4)
    q_c5.metric("Historical EOD Coverage", f"{qrep['companies_with_historical_prices']:,}")
    q_c6.metric("Missing / Incomplete", f"{qrep['companies_with_missing_data']:,}")
    q_c7.metric("Conflicting Sources", f"{qrep['companies_with_conflicting_sources']:,}")
    q_c8.metric(
        "Excluded (Verified Screen)", f"{qrep['companies_excluded_from_verified_screening']:,}"
    )

    st.dataframe(
        pd.DataFrame(qrep["coverage_matrix"]),
        use_container_width=True,
        hide_index=True,
    )

    # 3. Local Update Schedule Status
    st.markdown(
        '<div class="section-header">Local Automatic Update Schedule</div>',
        unsafe_allow_html=True,
    )
    sched_rows = [
        {
            "Task": s.label,
            "Cadence": s.cadence_label,
            "Update Due": "YES" if s.is_due else "NO",
            "Status": s.status_note,
        }
        for s in get_local_schedule_status(session)
    ]
    st.dataframe(pd.DataFrame(sched_rows), use_container_width=True, hide_index=True)

    # Verification status breakdown
    status_counts = session.execute(
        select(
            FinancialMetric.verification_status,
            func.count(FinancialMetric.id).label("Records"),
        ).group_by(FinancialMetric.verification_status)
    ).all()
    if status_counts:
        st.markdown(
            '<div class="section-header">Financial Record Verification Breakdown</div>',
            unsafe_allow_html=True,
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {"Verification Status": r[0].upper(), "Metric Records": r[1]}
                    for r in status_counts
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

    # Modular Market Data Providers
    st.markdown(
        '<div class="section-header">Registered Zero-Cost Market Data Adapters</div>',
        unsafe_allow_html=True,
    )
    providers = [p.__dict__ for p in list_registered_providers()]
    st.dataframe(pd.DataFrame(providers), use_container_width=True, hide_index=True)

    # Recent Ingestion Jobs & Data Sources
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(
            '<div class="section-header">Database Data Sources</div>', unsafe_allow_html=True
        )
        sources = session.scalars(select(DataSource).order_by(DataSource.id)).all()
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Name": s.name,
                        "Type": s.source_type,
                        "Verified": s.is_verified,
                        "Description": s.description,
                    }
                    for s in sources
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

    with c2:
        st.markdown(
            '<div class="section-header">Recent Ingestion Jobs & Imports</div>',
            unsafe_allow_html=True,
        )
        jobs = session.scalars(
            select(IngestionJob).order_by(desc(IngestionJob.started_at)).limit(10)
        ).all()
        if jobs:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Job": j.job_name,
                            "Status": j.status,
                            "Processed": j.records_processed,
                            "Inserted": j.records_inserted,
                            "Updated": j.records_updated,
                            "Started": j.started_at,
                        }
                        for j in jobs
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        imports = session.scalars(
            select(ImportedFile).order_by(desc(ImportedFile.created_at)).limit(10)
        ).all()
        if imports:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Filename": imp.filename,
                            "Format": imp.file_format,
                            "Rows": imp.row_count,
                            "Status": imp.status,
                            "SHA-256 (prefix)": imp.file_hash[:12],
                            "Imported At": imp.created_at,
                        }
                        for imp in imports
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        elif not jobs:
            st.info("No ingestion jobs or spreadsheets uploaded yet.")

    # Quality & Audit Logs
    q1, q2 = st.columns(2)
    with q1:
        st.markdown(
            '<div class="section-header">Recent Data Quality Logs</div>', unsafe_allow_html=True
        )
        qlogs = session.scalars(
            select(DataQualityLog).order_by(desc(DataQualityLog.created_at)).limit(25)
        ).all()
        if qlogs:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Severity": q.severity,
                            "Issue Type": q.issue_type,
                            "Details": str(q.details),
                            "Created": q.created_at,
                        }
                        for q in qlogs
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No data quality warnings logged.")

    with q2:
        st.markdown('<div class="section-header">System Audit Log</div>', unsafe_allow_html=True)
        audits = session.scalars(
            select(AuditLog).order_by(desc(AuditLog.created_at)).limit(25)
        ).all()
        if audits:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Action": a.action,
                            "Entity": f"{a.entity_type}:{a.entity_id}",
                            "Details": str(a.details),
                            "Timestamp": a.created_at,
                        }
                        for a in audits
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )

    master_count = session.scalar(select(func.count(Company.id))) or 0
    st.caption(f"Database currently stores {master_count:,} company master records.")
    if st.button("Ensure Demo Dataset Seeded"):
        res = seed_demo_database(session)
        st.info(f"Seed check result: {res}")
