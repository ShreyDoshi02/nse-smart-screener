"""Zero-cost modular market data ingestion pipeline and strict quality reporting."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.models import (
    AuditLog,
    Company,
    DataSource,
    FinancialMetric,
    FinancialYear,
    HistoricalPrice,
    IngestionJob,
    MarketData,
)
from integrations.market_data.nse_filings import (
    NSEQuarterlyFilingRow,
    fetch_nse_quarterly_results,
)
from integrations.market_data.nse_master import NSEMasterRecord, fetch_nse_equity_master
from integrations.market_data.nse_mcp import NSEMCPClient

NSE_MASTER_SOURCE = "NSE Official Equity Master (EQUITY_L.csv)"
NSE_MCP_CM_SOURCE = "NSE Official CM Market MCP (Delayed 1-3 min)"
NSE_MCP_BHAVCOPY_SOURCE = "NSE Official Bhavcopy MCP (EOD Historical)"
NSE_FILINGS_SOURCE = "NSE Official Corporate Filings (Financial Results)"


def _get_or_create_source(
    session: Session,
    *,
    name: str,
    source_type: str,
    base_url: str,
    is_verified: bool,
    description: str,
) -> DataSource:
    src = session.scalar(select(DataSource).where(DataSource.name == name))
    if src is None:
        src = DataSource(
            name=name,
            source_type=source_type,
            base_url=base_url,
            is_verified=is_verified,
            description=description,
        )
        session.add(src)
        session.flush()
    return src


def _parse_iso_dt(raw: str | None) -> datetime | None:
    if not raw or not str(raw).strip():
        return None
    text = str(raw).strip().replace("Z", "+00:00")
    for fmt in (None, "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.fromisoformat(text) if fmt is None else datetime.strptime(text, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return dt
        except ValueError:
            continue
    return None


def _safe_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num


def sync_nse_company_master(
    session: Session,
    *,
    records: list[NSEMasterRecord] | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    """Sync listed NSE equities into ``companies`` using symbol + ISIN deduplication."""
    now = datetime.now(UTC)
    job = IngestionJob(
        job_name="sync_nse_master",
        source_name=NSE_MASTER_SOURCE,
        status="running",
        started_at=now,
    )
    session.add(job)
    session.flush()

    try:
        if records is None:
            fetched_records, source_url = fetch_nse_equity_master()
        else:
            fetched_records = records
            source_url = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"

        if limit is not None:
            fetched_records = fetched_records[:limit]

        _get_or_create_source(
            session,
            name=NSE_MASTER_SOURCE,
            source_type="nse_master",
            base_url=source_url,
            is_verified=True,
            description="Official NSE listed equity master CSV (free public archive).",
        )

        existing_by_sym = {c.nse_symbol.upper(): c for c in session.scalars(select(Company)).all()}
        existing_by_isin = {c.isin.upper(): c for c in existing_by_sym.values() if c.isin}

        inserted = 0
        updated = 0
        for rec in fetched_records:
            sym = rec.nse_symbol.strip().upper()
            isin_up = rec.isin.strip().upper() if rec.isin else None
            comp = existing_by_sym.get(sym) or (existing_by_isin.get(isin_up) if isin_up else None)
            if comp is None:
                comp = Company(
                    nse_symbol=sym,
                    previous_symbols=[],
                    company_name=rec.company_name,
                    isin=isin_up,
                    sector="NSE Listed Equity",
                    industry=f"Series {rec.series}",
                    market_cap_category="Unclassified",
                    reporting_currency="INR",
                    series=rec.series,
                    listing_date=rec.listing_date,
                    face_value=rec.face_value,
                    listing_status="ACTIVE",
                    data_source=NSE_MASTER_SOURCE,
                    last_updated_at=now,
                    is_active=True,
                )
                session.add(comp)
                existing_by_sym[sym] = comp
                if isin_up:
                    existing_by_isin[isin_up] = comp
                inserted += 1
            else:
                changed = False
                if isin_up and not comp.isin:
                    comp.isin = isin_up
                    existing_by_isin[isin_up] = comp
                    changed = True
                if rec.listing_date and comp.listing_date is None:
                    comp.listing_date = rec.listing_date
                    changed = True
                if rec.series and not comp.series:
                    comp.series = rec.series
                    changed = True
                if rec.face_value is not None and comp.face_value is None:
                    comp.face_value = rec.face_value
                    changed = True
                if comp.data_source is None:
                    comp.data_source = NSE_MASTER_SOURCE
                    changed = True
                comp.last_updated_at = now
                if changed:
                    updated += 1

        job.status = "completed"
        job.records_processed = len(fetched_records)
        job.records_inserted = inserted
        job.records_updated = updated
        job.completed_at = datetime.now(UTC)
        job.checkpoint_data = {"source_url": source_url}

        session.add(
            AuditLog(
                action="SYNC_NSE_MASTER",
                entity_type="companies",
                entity_id=str(job.id),
                details={
                    "processed": len(fetched_records),
                    "inserted": inserted,
                    "updated": updated,
                },
            )
        )
        session.commit()
        return {
            "status": "completed",
            "processed": len(fetched_records),
            "inserted": inserted,
            "updated": updated,
            "source_url": source_url,
        }
    except Exception as exc:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(UTC)
        session.commit()
        raise


def sync_nse_mcp_market_prices(
    session: Session,
    *,
    quotes: list[dict[str, Any]] | None = None,
    updated_at: str | None = None,
    max_companies: int | None = 1500,
    prefixes: list[str] | None = None,
    throttle_seconds: float = 0.15,
) -> dict[str, Any]:
    """Ingest delayed NSE market quotes (1-3 min delay) from Official NSE MCP."""
    now = datetime.now(UTC)
    job = IngestionJob(
        job_name="sync_nse_mcp_prices",
        source_name=NSE_MCP_CM_SOURCE,
        status="running",
        started_at=now,
    )
    session.add(job)
    session.flush()

    try:
        if quotes is None:
            client = NSEMCPClient(throttle_seconds=throttle_seconds)
            fetched_quotes, mcp_updated_at = client.fetch_bulk_equity_quotes(
                max_companies=max_companies, prefixes=prefixes
            )
        else:
            fetched_quotes = quotes[:max_companies] if max_companies else quotes
            mcp_updated_at = updated_at or now.isoformat()

        src = _get_or_create_source(
            session,
            name=NSE_MCP_CM_SOURCE,
            source_type="nse_mcp",
            base_url="https://mcp.nseindia.in/cmmkt/mcp",
            is_verified=True,
            description="Official NSE Capital Market MCP (Delayed 1-3 min, free public access).",
        )

        comp_by_sym = {c.nse_symbol.upper(): c for c in session.scalars(select(Company)).all()}
        inserted = 0
        updated = 0
        unmatched = 0

        for q in fetched_quotes:
            sym = str(q.get("symbol", "")).strip().upper()
            if not sym:
                continue
            comp = comp_by_sym.get(sym)
            if comp is None:
                unmatched += 1
                continue

            mkt_ts = _parse_iso_dt(q.get("latestTimestamp") or mcp_updated_at) or now
            trade_dt = mkt_ts.date()

            existing_md = session.scalar(
                select(MarketData).where(
                    MarketData.company_id == comp.id,
                    MarketData.as_of_date == trade_dt,
                    MarketData.source_id == src.id,
                )
            )

            ltp = _safe_float(q.get("lastTradedPrice"))
            prev_close = _safe_float(q.get("preClosePrice"))
            open_p = _safe_float(q.get("openPrice"))
            high_p = _safe_float(q.get("highPrice"))
            low_p = _safe_float(q.get("lowPrice"))
            vol = _safe_float(q.get("volume"))
            pct = _safe_float(q.get("perChange"))
            w52_h = _safe_float(q.get("fiftyTwoWeekHigh"))
            w52_l = _safe_float(q.get("fiftyTwoWeekLow"))

            label = "Delayed 1–3 min · Official NSE Market Data MCP"
            if existing_md is None:
                session.add(
                    MarketData(
                        company_id=comp.id,
                        source_id=src.id,
                        as_of_date=trade_dt,
                        market_price=ltp,
                        previous_close=prev_close,
                        open_price=open_p,
                        high_price=high_p,
                        low_price=low_p,
                        volume=vol,
                        pct_change=pct,
                        fifty_two_week_high=w52_h,
                        fifty_two_week_low=w52_l,
                        price_status="Delayed",
                        delay_note="Delayed by 1–3 minutes (Official NSE MCP)",
                        verification_status="verified",
                        data_label=label,
                        market_timestamp=mkt_ts,
                        retrieval_date=now,
                    )
                )
                inserted += 1
            else:
                existing_md.market_price = ltp
                existing_md.previous_close = prev_close
                existing_md.open_price = open_p
                existing_md.high_price = high_p
                existing_md.low_price = low_p
                existing_md.volume = vol
                existing_md.pct_change = pct
                existing_md.fifty_two_week_high = w52_h
                existing_md.fifty_two_week_low = w52_l
                existing_md.price_status = "Delayed"
                existing_md.delay_note = "Delayed by 1–3 minutes (Official NSE MCP)"
                existing_md.verification_status = "verified"
                existing_md.data_label = label
                existing_md.market_timestamp = mkt_ts
                existing_md.retrieval_date = now
                updated += 1

        job.status = "completed"
        job.records_processed = len(fetched_quotes)
        job.records_inserted = inserted
        job.records_updated = updated
        job.completed_at = datetime.now(UTC)
        job.checkpoint_data = {"unmatched_symbols": unmatched, "mcp_updated_at": mcp_updated_at}
        session.commit()

        return {
            "status": "completed",
            "processed": len(fetched_quotes),
            "inserted": inserted,
            "updated": updated,
            "unmatched": unmatched,
            "price_status": "Delayed",
        }
    except Exception as exc:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(UTC)
        session.commit()
        raise


def sync_nse_mcp_historical_prices(
    session: Session,
    *,
    symbols: list[str],
    months: int = 3,
    history_payloads: dict[str, dict[str, Any]] | None = None,
    throttle_seconds: float = 0.15,
) -> dict[str, Any]:
    """Ingest daily End-of-Day OHLCV history from Official NSE Bhavcopy MCP."""
    now = datetime.now(UTC)
    job = IngestionJob(
        job_name="sync_nse_mcp_history",
        source_name=NSE_MCP_BHAVCOPY_SOURCE,
        status="running",
        started_at=now,
    )
    session.add(job)
    session.flush()

    try:
        src = _get_or_create_source(
            session,
            name=NSE_MCP_BHAVCOPY_SOURCE,
            source_type="nse_mcp_bhavcopy",
            base_url="https://mcp.nseindia.in/bhavcopy/cm/mcp",
            is_verified=True,
            description="Official NSE Bhavcopy MCP (5Y EOD OHLCV historical store).",
        )
        comp_by_sym = {c.nse_symbol.upper(): c for c in session.scalars(select(Company)).all()}
        client = (
            None
            if history_payloads is not None
            else NSEMCPClient(throttle_seconds=throttle_seconds)
        )

        inserted = 0
        processed = 0
        for raw_sym in symbols:
            sym = raw_sym.strip().upper()
            comp = comp_by_sym.get(sym)
            if comp is None:
                continue
            payload = (
                history_payloads.get(sym, {})
                if history_payloads is not None
                else client.get_stock_history(sym, months=months, end_date="today")  # type: ignore[union-attr]
            )
            bars = payload.get("data") or []
            existing_dates = set(
                session.scalars(
                    select(HistoricalPrice.trade_date).where(
                        HistoricalPrice.company_id == comp.id,
                        HistoricalPrice.source_id == src.id,
                    )
                ).all()
            )
            for bar in bars:
                dt_str = str(bar.get("date") or "").strip()
                if not dt_str:
                    continue
                try:
                    t_date = date.fromisoformat(dt_str[:10])
                except ValueError:
                    continue
                processed += 1
                if t_date in existing_dates:
                    continue
                session.add(
                    HistoricalPrice(
                        company_id=comp.id,
                        source_id=src.id,
                        trade_date=t_date,
                        open_price=_safe_float(bar.get("open")),
                        high_price=_safe_float(bar.get("high")),
                        low_price=_safe_float(bar.get("low")),
                        close_price=_safe_float(bar.get("close") or bar.get("ltp")),
                        prev_close=_safe_float(bar.get("prevClose")),
                        volume=_safe_float(bar.get("volume")),
                        traded_value=_safe_float(bar.get("totalTradedValue")),
                        price_status="End of Day",
                        verification_status="verified",
                        retrieval_date=now,
                    )
                )
                existing_dates.add(t_date)
                inserted += 1

        job.status = "completed"
        job.records_processed = processed
        job.records_inserted = inserted
        job.completed_at = datetime.now(UTC)
        session.commit()
        return {"status": "completed", "processed_bars": processed, "inserted_bars": inserted}
    except Exception as exc:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(UTC)
        session.commit()
        raise


def sync_nse_quarterly_filings(
    session: Session,
    *,
    symbols: list[str],
    filing_rows: list[NSEQuarterlyFilingRow] | None = None,
    throttle_seconds: float = 0.35,
) -> dict[str, Any]:
    """Ingest official NSE quarterly financial results (Revenue, Net Profit, EBIT proxy, EPS)."""
    now = datetime.now(UTC)
    job = IngestionJob(
        job_name="sync_nse_quarterly_filings",
        source_name=NSE_FILINGS_SOURCE,
        status="running",
        started_at=now,
    )
    session.add(job)
    session.flush()

    try:
        rows = (
            filing_rows
            if filing_rows is not None
            else fetch_nse_quarterly_results(symbols, throttle_seconds=throttle_seconds)
        )
        src = _get_or_create_source(
            session,
            name=NSE_FILINGS_SOURCE,
            source_type="nse_filing",
            base_url="https://www.nseindia.com/companies-listing/corporate-filings-financial-results",
            is_verified=True,
            description="Official NSE Corporate Filings Quarterly Results (INR Cr).",
        )
        comp_by_sym = {c.nse_symbol.upper(): c for c in session.scalars(select(Company)).all()}
        fy_by_lbl = {fy.fy_label: fy for fy in session.scalars(select(FinancialYear)).all()}

        inserted = 0
        updated = 0
        for r in rows:
            comp = comp_by_sym.get(r.nse_symbol.upper())
            if comp is None:
                continue
            fy = fy_by_lbl.get(r.fy_label)
            if fy is None:
                digits = "".join(ch for ch in r.fy_label if ch.isdigit())
                end_yr = 2000 + int(digits) if digits else 2026
                fy = FinancialYear(fy_label=r.fy_label, fy_end_year=end_yr)
                session.add(fy)
                session.flush()
                fy_by_lbl[r.fy_label] = fy

            ebit_val = round(r.pbt_cr + (r.interest_cr or 0.0), 2) if r.pbt_cr is not None else None
            pairs = [
                ("revenue", r.revenue_cr, "INR_CR"),
                ("net_profit", r.net_profit_cr, "INR_CR"),
                ("ebit", ebit_val, "INR_CR"),
                ("eps", r.eps, "INR"),
            ]
            for m_name, val, unit in pairs:
                if val is None:
                    continue
                existing = session.scalar(
                    select(FinancialMetric).where(
                        FinancialMetric.company_id == comp.id,
                        FinancialMetric.financial_year_id == fy.id,
                        FinancialMetric.statement_type == "standalone",
                        FinancialMetric.statement_period == "quarterly",
                        FinancialMetric.period_label == r.period_label,
                        FinancialMetric.metric_name == m_name,
                        FinancialMetric.source_id == src.id,
                    )
                )
                if existing is None:
                    session.add(
                        FinancialMetric(
                            company_id=comp.id,
                            financial_year_id=fy.id,
                            source_id=src.id,
                            statement_type="standalone",
                            statement_period="quarterly",
                            period_label=r.period_label,
                            metric_name=m_name,
                            metric_value=val,
                            unit=unit,
                            is_reported=True,
                            verification_status="verified",
                            data_label=f"Official NSE Filing ({r.period_label})",
                            source_document=r.source_url,
                            reporting_date=r.to_date,
                            retrieval_date=now,
                        )
                    )
                    inserted += 1
                else:
                    existing.metric_value = val
                    existing.reporting_date = r.to_date
                    existing.retrieval_date = now
                    updated += 1

        job.status = "completed"
        job.records_processed = len(rows)
        job.records_inserted = inserted
        job.records_updated = updated
        job.completed_at = datetime.now(UTC)
        session.commit()
        return {
            "status": "completed",
            "processed_rows": len(rows),
            "inserted_metrics": inserted,
            "updated_metrics": updated,
        }
    except Exception as exc:
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(UTC)
        session.commit()
        raise


def get_data_quality_report(session: Session) -> dict[str, Any]:
    """Build strict Zero-Hallucination data coverage & quality metrics."""
    total_companies = session.scalar(select(func.count(Company.id))) or 0

    verified_price_companies = (
        session.scalar(
            select(func.count(func.distinct(MarketData.company_id))).where(
                MarketData.verification_status == "verified",
                MarketData.market_price.is_not(None),
            )
        )
        or 0
    )

    hist_price_companies = (
        session.scalar(
            select(func.count(func.distinct(HistoricalPrice.company_id))).where(
                HistoricalPrice.verification_status == "verified"
            )
        )
        or 0
    )

    verified_annual_rows = session.execute(
        select(
            FinancialMetric.company_id,
            FinancialMetric.financial_year_id,
            FinancialMetric.metric_name,
            FinancialMetric.metric_value,
            FinancialMetric.source_id,
        ).where(
            FinancialMetric.verification_status.in_(["verified", "calculated"]),
            FinancialMetric.statement_period == "annual",
        )
    ).all()

    annual_company_fys: dict[int, set[int]] = defaultdict(set)
    conflict_checker: dict[tuple[int, int, str], set[float]] = defaultdict(set)
    for cid, fy_id, m_name, val, _sid in verified_annual_rows:
        if val is not None:
            annual_company_fys[cid].add(fy_id)
            conflict_checker[(cid, fy_id, m_name)].add(round(float(val), 4))

    verified_annual_companies = len(annual_company_fys)
    complete_5y_verified = sum(1 for fys in annual_company_fys.values() if len(fys) >= 5)
    conflicting_companies = len(
        {cid for (cid, _fy, _m), vals in conflict_checker.items() if len(vals) > 1}
    )

    verified_quarterly_companies = (
        session.scalar(
            select(func.count(func.distinct(FinancialMetric.company_id))).where(
                FinancialMetric.verification_status.in_(["verified", "calculated"]),
                FinancialMetric.statement_period == "quarterly",
                FinancialMetric.metric_value.is_not(None),
            )
        )
        or 0
    )

    demo_companies = (
        session.scalar(
            select(func.count(func.distinct(FinancialMetric.company_id))).where(
                FinancialMetric.verification_status == "demo"
            )
        )
        or 0
    )
    unverified_companies = (
        session.scalar(
            select(func.count(func.distinct(FinancialMetric.company_id))).where(
                FinancialMetric.verification_status.in_(["unverified", "user_imported"])
            )
        )
        or 0
    )

    missing_or_incomplete = max(0, total_companies - complete_5y_verified)
    excluded_from_verified_screening = max(0, total_companies - verified_annual_companies)

    coverage_matrix = [
        {
            "Coverage Layer": "1. Company Master (NSE Symbol + ISIN)",
            "Covered Companies": total_companies,
            "Total Master": total_companies,
            "Status": "VERIFIED (Official NSE Archive)"
            if total_companies > 120
            else "DEMO / SEEDED",
        },
        {
            "Coverage Layer": "2. Market Prices (Delayed 1–3 min)",
            "Covered Companies": verified_price_companies,
            "Total Master": total_companies,
            "Status": "VERIFIED (Delayed NSE MCP)" if verified_price_companies else "UNAVAILABLE",
        },
        {
            "Coverage Layer": "3. Historical Prices (Daily EOD OHLCV)",
            "Covered Companies": hist_price_companies,
            "Total Master": total_companies,
            "Status": "VERIFIED (End of Day Bhavcopy MCP)"
            if hist_price_companies
            else "UNAVAILABLE",
        },
        {
            "Coverage Layer": "4. Annual Financial Statements (Verified)",
            "Covered Companies": verified_annual_companies,
            "Total Master": total_companies,
            "Status": "VERIFIED (Official Filings)"
            if verified_annual_companies
            else "PENDING OFFICIAL FILINGS",
        },
        {
            "Coverage Layer": "5. Quarterly Financial Statements (Verified)",
            "Covered Companies": verified_quarterly_companies,
            "Total Master": total_companies,
            "Status": "VERIFIED (Official Filings)"
            if verified_quarterly_companies
            else "PENDING OFFICIAL FILINGS",
        },
        {
            "Coverage Layer": "6. Financial Ratios (Calculated from Verified)",
            "Covered Companies": verified_annual_companies,
            "Total Master": total_companies,
            "Status": "CALCULATED (Deterministic Python)"
            if verified_annual_companies
            else "DEMO ONLY",
        },
    ]

    return {
        "total_companies": total_companies,
        "companies_with_verified_prices": verified_price_companies,
        "companies_with_historical_prices": hist_price_companies,
        "companies_with_verified_annual_financials": verified_annual_companies,
        "companies_with_verified_quarterly_financials": verified_quarterly_companies,
        "companies_with_complete_5y_verified": complete_5y_verified,
        "companies_with_missing_data": missing_or_incomplete,
        "companies_with_conflicting_sources": conflicting_companies,
        "companies_excluded_from_verified_screening": excluded_from_verified_screening,
        "demo_only_companies": demo_companies,
        "unverified_import_companies": unverified_companies,
        "coverage_matrix": coverage_matrix,
    }
