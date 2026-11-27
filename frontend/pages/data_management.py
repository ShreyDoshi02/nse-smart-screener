"""Module 5: Financial Data Management, Provenance & Provider Architecture."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from data.sample.demo_dataset import seed_demo_database
from database.models import (
    AuditLog,
    DataQualityLog,
    DataSource,
    FinancialMetric,
    ImportedFile,
)
from frontend.components.ui_helpers import render_provenance_banner
from integrations.market_data.base import list_registered_providers


def render_data_management(session: Session) -> None:
    st.title("Financial Data Management & Provenance")
    st.caption(
        "Inspect data sources, verification statuses, audit trails, quality logs, and modular provider adapters."
    )
    render_provenance_banner()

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
        '<div class="section-header">Registered Market Data Adapters</div>', unsafe_allow_html=True
    )
    providers = [p.__dict__ for p in list_registered_providers()]
    st.dataframe(pd.DataFrame(providers), use_container_width=True, hide_index=True)

    # Data Sources & Imported Files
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
            '<div class="section-header">Imported Spreadsheets History</div>',
            unsafe_allow_html=True,
        )
        imports = session.scalars(
            select(ImportedFile).order_by(desc(ImportedFile.created_at)).limit(20)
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
        else:
            st.info("No spreadsheets uploaded yet.")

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

    if st.button("Ensure Demo Dataset Seeded"):
        res = seed_demo_database(session)
        st.info(f"Seed check result: {res}")
