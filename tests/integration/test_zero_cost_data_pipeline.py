"""Staged tests (20 -> 100 -> 500 -> 1,000+ companies) for zero-cost data pipeline & Zero-Hallucination rules."""

from __future__ import annotations

import time
from datetime import date
from pathlib import Path

import pytest

from backend.services.ingestion_service import (
    get_data_quality_report,
    sync_nse_company_master,
    sync_nse_mcp_historical_prices,
    sync_nse_mcp_market_prices,
)
from backend.services.screener_service import (
    execute_and_optionally_persist_screening,
    get_company_detail,
)
from core.config import AppSettings
from core.local_scheduler import get_local_schedule_status
from core.screening_engine import default_screening_strategy
from data.sample.demo_dataset import seed_demo_database
from database.connection import get_session_factory, init_db
from integrations.market_data.nse_master import NSEMasterRecord, parse_nse_equity_csv
from integrations.market_data.upstox_adapter import UpstoxPrivateAdapter


def _build_master_records(count: int) -> list[NSEMasterRecord]:
    return [
        NSEMasterRecord(
            nse_symbol=f"NSECO{i:04d}",
            company_name=f"NSE Listed Company {i:04d} Ltd",
            series="EQ",
            listing_date=date(2015, 1, 15),
            isin=f"INE{i:06d}0101",
            face_value=10.0,
        )
        for i in range(count)
    ]


def _build_mcp_quotes(count: int) -> list[dict]:
    return [
        {
            "symbol": f"NSECO{i:04d}",
            "series": "EQ",
            "openPrice": 100.0 + (i % 50),
            "highPrice": 105.0 + (i % 50),
            "lowPrice": 98.0 + (i % 50),
            "preClosePrice": 99.5 + (i % 50),
            "lastTradedPrice": 102.0 + (i % 50),
            "perChange": 2.51,
            "volume": 100000 + i * 10,
            "fiftyTwoWeekHigh": 140.0,
            "fiftyTwoWeekLow": 75.0,
            "latestTimestamp": "2026-11-27 16:00:00",
        }
        for i in range(count)
    ]


@pytest.mark.parametrize("stage_count", [20, 100, 500, 1100])
def test_staged_master_and_delayed_price_ingestion(tmp_path: Path, stage_count: int) -> None:
    db_file = tmp_path / f"stage_{stage_count}.db"
    db_url = f"sqlite:///{db_file}"
    init_db(db_url)
    factory = get_session_factory(db_url)

    with factory() as session:
        t0 = time.perf_counter()
        m_res = sync_nse_company_master(session, records=_build_master_records(stage_count))
        assert m_res["processed"] == stage_count
        assert m_res["inserted"] == stage_count

        # Idempotent re-sync should not duplicate companies
        m_res_2 = sync_nse_company_master(session, records=_build_master_records(stage_count))
        assert m_res_2["inserted"] == 0

        p_res = sync_nse_mcp_market_prices(
            session,
            quotes=_build_mcp_quotes(stage_count),
            max_companies=stage_count,
        )
        assert p_res["inserted"] == stage_count
        assert p_res["price_status"] == "Delayed"

        # Verify delayed status & zero-hallucination quality report
        qrep = get_data_quality_report(session)
        assert qrep["total_companies"] == stage_count
        assert qrep["companies_with_verified_prices"] == stage_count
        assert qrep["companies_with_verified_annual_financials"] == 0
        assert qrep["companies_excluded_from_verified_screening"] == stage_count

        # Verified-only screening must NOT fabricate data or include incomplete companies
        batch = execute_and_optionally_persist_screening(
            session, default_screening_strategy(), verified_only=True
        )
        assert batch.passed_count == 0
        elapsed = time.perf_counter() - t0
        assert elapsed < 15.0


def test_demo_data_excluded_in_verified_only_mode(tmp_path: Path) -> None:
    db_file = tmp_path / "zero_hallucination.db"
    db_url = f"sqlite:///{db_file}"
    init_db(db_url)
    factory = get_session_factory(db_url)

    with factory() as session:
        seed_demo_database(session)
        demo_batch = execute_and_optionally_persist_screening(
            session, default_screening_strategy(), verified_only=False
        )
        assert demo_batch.total_evaluated >= 100

        verified_batch = execute_and_optionally_persist_screening(
            session, default_screening_strategy(), verified_only=True
        )
        assert verified_batch.total_evaluated == 0
        assert verified_batch.passed_count == 0


def test_nse_csv_parser_and_historical_prices_and_scheduler(tmp_path: Path) -> None:
    sample_csv = (
        "SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, MARKET LOT, ISIN NUMBER, FACE VALUE\n"
        "TCS,Tata Consultancy Services Limited,EQ,25-AUG-2004,1,1,INE467B01029,1\n"
        "INFY,Infosys Limited,EQ,08-FEB-1995,5,1,INE009A01021,5\n"
    )
    parsed = parse_nse_equity_csv(sample_csv)
    assert len(parsed) == 2
    assert parsed[0].isin == "INE467B01029"

    db_file = tmp_path / "hist_sched.db"
    db_url = f"sqlite:///{db_file}"
    init_db(db_url)
    factory = get_session_factory(db_url)

    with factory() as session:
        sync_nse_company_master(session, records=parsed)
        sync_nse_mcp_market_prices(
            session,
            quotes=[
                {
                    "symbol": "TCS",
                    "lastTradedPrice": 2572.5,
                    "preClosePrice": 2640.3,
                    "openPrice": 2629.9,
                    "highPrice": 2629.9,
                    "lowPrice": 2563.1,
                    "volume": 3272501,
                    "perChange": -2.57,
                    "latestTimestamp": "2026-11-27 16:00:28",
                }
            ],
        )
        hist_res = sync_nse_mcp_historical_prices(
            session,
            symbols=["TCS"],
            history_payloads={
                "TCS": {
                    "data": [
                        {
                            "date": "2026-11-27",
                            "open": 2629.9,
                            "high": 2629.9,
                            "low": 2563.1,
                            "close": 2572.5,
                            "prevClose": 2640.3,
                            "volume": 3272501,
                            "totalTradedValue": 8.45e9,
                        }
                    ]
                }
            },
        )
        assert hist_res["inserted_bars"] == 1

        detail = get_company_detail(session, "TCS")
        assert detail is not None
        assert detail["company"]["price_status"] == "Delayed"
        assert "1–3 minutes" in detail["company"]["delay_note"]
        assert len(detail["historical_prices"]) == 1

        sched = get_local_schedule_status(session)
        by_key = {s.task_key: s for s in sched}
        assert by_key["sync_nse_master"].is_due is False
        assert by_key["sync_nse_mcp_prices"].is_due is False
        assert by_key["sync_nse_mcp_history"].is_due is False


def test_upstox_optional_private_adapter_disabled_by_default() -> None:
    adapter = UpstoxPrivateAdapter(AppSettings(UPSTOX_ENABLED=False, UPSTOX_ACCESS_TOKEN=""))
    st = adapter.status()
    assert st.enabled is False
    with pytest.raises(RuntimeError):
        adapter.fetch_market_quotes(["NSE_EQ|INE467B01029"])
