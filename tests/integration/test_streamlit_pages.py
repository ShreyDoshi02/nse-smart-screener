"""Headless Streamlit AppTest verification across all 9 pages after 3D transformation."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from data.sample.demo_dataset import seed_demo_database
from database.connection import get_session_factory, init_db


def test_all_nine_streamlit_pages_render_without_exceptions(monkeypatch, tmp_path: Path) -> None:
    db_file = tmp_path / "apptest_screener.db"
    db_url = f"sqlite:///{db_file}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    import database.connection as db_conn
    from core.config import get_settings

    get_settings.cache_clear()
    db_conn._engine = None
    db_conn._session_factory = None
    init_db(db_url)
    with get_session_factory(db_url)() as sess:
        seed_demo_database(sess)

    app_path = Path(__file__).resolve().parents[2] / "frontend" / "app.py"
    at = AppTest.from_file(app_path, default_timeout=20)
    at.run()
    assert not at.exception, f"Dashboard raised exception: {at.exception}"
    assert any("Main Dashboard" in t.value for t in at.title)

    pages_to_visit = [
        ("Stock Screener", "Stock Screener"),
        ("Company Analysis", "Company Analysis"),
        ("Saved Screeners", "Saved Screeners"),
        ("Excel Import", "Excel & CSV Import"),
        ("Excel Comparison", "Excel vs Python Comparison"),
        ("Data Management", "Financial Data Management & Provenance"),
        ("Smart Financial Assistant", "Smart Financial Assistant"),
        ("Settings", "Settings & Financial Formula Configuration"),
    ]

    for nav_label, expected_title in pages_to_visit:
        at.sidebar.radio[0].set_value(nav_label).run()
        assert not at.exception, f"Page {nav_label!r} raised exception: {at.exception}"
        assert any(expected_title in t.value for t in at.title)

    get_settings.cache_clear()
    db_conn._engine = None
    db_conn._session_factory = None
