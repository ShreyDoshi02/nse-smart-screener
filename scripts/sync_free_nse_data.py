"""One-command zero-cost sync of NSE Company Master, Delayed MCP Quotes & EOD History."""

from __future__ import annotations

from backend.services.ingestion_service import (
    get_data_quality_report,
    sync_nse_company_master,
    sync_nse_mcp_historical_prices,
    sync_nse_mcp_market_prices,
)
from database.connection import init_db, session_scope


def main() -> None:
    init_db()
    with session_scope() as session:
        m_res = sync_nse_company_master(session)
        print("NSE Master Sync:", m_res)

        p_res = sync_nse_mcp_market_prices(session, max_companies=1500, throttle_seconds=0.12)
        print("NSE MCP Delayed Quotes Sync:", p_res)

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
            session, symbols=sample_syms, months=3, throttle_seconds=0.12
        )
        print("NSE Bhavcopy EOD History Sync:", h_res)

        qrep = get_data_quality_report(session)
        print("Data Quality Summary:", {k: v for k, v in qrep.items() if k != "coverage_matrix"})


if __name__ == "__main__":
    main()
