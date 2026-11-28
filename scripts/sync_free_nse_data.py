"""One-command zero-cost sync of NSE Company Master, Delayed MCP Quotes, EOD History & Filings."""

from __future__ import annotations

from backend.services.ingestion_service import (
    get_data_quality_report,
    sync_nse_company_master,
    sync_nse_mcp_historical_prices,
    sync_nse_mcp_market_prices,
    sync_nse_quarterly_filings,
)
from database.connection import init_db, session_scope


def main() -> None:
    init_db()
    with session_scope() as session:
        m_res = sync_nse_company_master(session)
        print("NSE Master Sync:", m_res)

        p_res = sync_nse_mcp_market_prices(session, max_companies=None, throttle_seconds=0.10)
        print("NSE MCP Delayed Quotes Sync (ALL):", p_res)

        sample_syms = [
            "TCS",
            "INFY",
            "RELIANCE",
            "HDFCBANK",
            "ICICIBANK",
            "SBIN",
            "ITC",
            "LT",
            "SUNPHARMA",
            "PIDILITIND",
        ]
        h_res = sync_nse_mcp_historical_prices(
            session, symbols=sample_syms, months=3, throttle_seconds=0.10
        )
        print("NSE Bhavcopy EOD History Sync:", h_res)

        f_res = sync_nse_quarterly_filings(session, symbols=sample_syms, throttle_seconds=0.30)
        print("NSE Quarterly Filings Sync:", f_res)

        qrep = get_data_quality_report(session)
        print("Data Quality Summary:", {k: v for k, v in qrep.items() if k != "coverage_matrix"})


if __name__ == "__main__":
    main()
