"""Integration tests for DB seeding, imports, saved strategies, and FastAPI."""

from __future__ import annotations

import asyncio
import io
from pathlib import Path

import httpx
import pandas as pd
import pytest
from argon2 import PasswordHasher

from backend.main import create_app
from backend.services.import_service import commit_validated_import
from backend.services.screener_service import (
    delete_strategy,
    execute_and_optionally_persist_screening,
    get_company_detail,
    get_dashboard_summary,
    list_strategies,
    rename_strategy,
    save_strategy,
)
from core.config import DEMO_DATA_LABEL
from core.excel_io import read_tabular_file
from core.screening_engine import ScreeningConditionSpec, ScreeningStrategySpec
from core.validation import suggest_column_mapping, validate_mapped_dataframe
from data.sample.demo_dataset import seed_demo_database
from database.connection import get_session_factory, init_db
from database.models import Company, FinancialMetric, User


@pytest.fixture()
def db_session(tmp_path: Path):
    db_file = tmp_path / "test_screener.db"
    db_url = f"sqlite:///{db_file}"
    init_db(db_url)
    factory = get_session_factory(db_url)
    with factory() as session:
        seed_demo_database(session)
        yield session


def test_seed_contains_at_least_100_demo_companies_and_5y_history(db_session) -> None:
    count = db_session.query(Company).count()
    assert count >= 100
    sample_metric = db_session.query(FinancialMetric).first()
    assert sample_metric is not None
    assert sample_metric.verification_status == "demo"
    assert sample_metric.data_label == DEMO_DATA_LABEL

    detail = get_company_detail(db_session, "TCS")
    assert detail is not None
    assert len(detail["five_year_latest_first"]) == 5
    assert detail["five_year_latest_first"][0]["fy_label"] == "FY26"


def test_saved_strategies_crud_and_dashboard_stats(db_session) -> None:
    spec = ScreeningStrategySpec(
        name="High ROE Low Debt",
        description="Custom test strategy",
        conditions=[
            ScreeningConditionSpec(metric_key="roe", operator="gte", threshold_min=20.0),
            ScreeningConditionSpec(metric_key="debt_to_equity", operator="lte", threshold_max=0.3),
        ],
    )
    saved = save_strategy(db_session, spec)
    assert saved.id is not None

    renamed = rename_strategy(db_session, saved.id, "High ROE Renamed")
    assert renamed.name == "High ROE Renamed"

    batch = execute_and_optionally_persist_screening(
        db_session, spec, strategy_id=saved.id, persist_run=True
    )
    assert batch.total_evaluated >= 100

    dash = get_dashboard_summary(db_session)
    assert dash["kpis"]["total_companies"] >= 100
    assert len(dash["recent_runs"]) >= 1

    assert delete_strategy(db_session, saved.id) is True
    assert all(s.id != saved.id for s in list_strategies(db_session))


def test_excel_and_csv_import_no_silent_overwrite(db_session) -> None:
    import_df = pd.DataFrame(
        [
            {
                "NSE Symbol": "NEWCHEM",
                "Company Name": "New Chem Sample Ltd",
                "Sector": "Chemicals",
                "FY": "FY26",
                "Revenue": 1500.0,
                "Net Profit": 240.0,
                "EBIT": 320.0,
                "Total Debt": 45.0,
                "Shareholders Equity": 900.0,
                "EPS": 24.0,
                "Market Cap": 5200.0,
                "Market Price": 520.0,
            }
        ]
    )
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        import_df.to_excel(writer, index=False)
    xlsx_bytes = buf.getvalue()

    df_parsed, _ = read_tabular_file(xlsx_bytes, "newchem.xlsx")
    mapping = suggest_column_mapping(list(df_parsed.columns))
    report = validate_mapped_dataframe(df_parsed, mapping)
    assert report.is_valid is True

    first_res = commit_validated_import(
        db_session,
        filename="newchem.xlsx",
        file_bytes=xlsx_bytes,
        column_mapping=mapping,
        report=report,
        overwrite_user_imported=False,
    )
    assert first_res["companies_created"] == 1
    assert first_res["metrics_inserted"] > 0

    # Re-importing without overwrite skips existing metrics rather than silently overwriting
    second_res = commit_validated_import(
        db_session,
        filename="newchem.xlsx",
        file_bytes=xlsx_bytes,
        column_mapping=mapping,
        report=report,
        overwrite_user_imported=False,
    )
    assert second_res["metrics_inserted"] == 0
    assert second_res["metrics_skipped"] > 0

    # CSV parsing check
    csv_bytes = import_df.to_csv(index=False).encode("utf-8")
    csv_df, _ = read_tabular_file(csv_bytes, "newchem.csv")
    assert len(csv_df) == 1


def test_user_password_is_hashed_not_plaintext(db_session) -> None:
    ph = PasswordHasher()
    pw_hash = ph.hash("StrongMentorPass#2026")
    user = User(username="mentor1", email="mentor@example.com", password_hash=pw_hash)
    db_session.add(user)
    db_session.commit()
    stored = db_session.query(User).filter_by(username="mentor1").one()
    assert stored.password_hash != "StrongMentorPass#2026"
    assert ph.verify(stored.password_hash, "StrongMentorPass#2026") is True


def test_fastapi_endpoints(monkeypatch, tmp_path: Path) -> None:
    db_path = tmp_path / "api_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    import database.connection as db_conn
    from core.config import get_settings

    get_settings.cache_clear()
    db_conn._engine = None
    db_conn._session_factory = None

    app = create_app()
    init_db(f"sqlite:///{db_path}")
    with get_session_factory(f"sqlite:///{db_path}")() as seed_sess:
        seed_demo_database(seed_sess)

    async def _run_api_checks() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            assert (await client.get("/health")).status_code == 200
            dash = await client.get("/api/v1/dashboard")
            assert dash.status_code == 200
            assert dash.json()["kpis"]["total_companies"] >= 100

            comp = await client.get("/api/v1/companies/TCS")
            assert comp.status_code == 200
            assert len(comp.json()["five_year_latest_first"]) == 5

            screen = await client.post(
                "/api/v1/screen",
                json={"strategy": {"name": "API Screen", "conditions": []}},
            )
            assert screen.status_code == 200
            assert screen.json()["total_evaluated"] >= 100

            ask = await client.post(
                "/api/v1/assistant/ask",
                json={"question": "What does ROE mean?", "nse_symbol": "TCS"},
            )
            assert ask.status_code == 200
            assert ask.json()["mode"] == "deterministic_fallback"

    asyncio.run(_run_api_checks())

    get_settings.cache_clear()
    db_conn._engine = None
    db_conn._session_factory = None
