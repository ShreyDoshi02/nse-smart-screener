"""Playwright end-to-end browser tests for Streamlit UI on desktop and mobile viewports."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Generator
from pathlib import Path

import httpx
import pytest


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def streamlit_url(tmp_path_factory: pytest.TempPathFactory) -> Generator[str, None, None]:
    port = _free_port()
    db_file = tmp_path_factory.mktemp("e2e") / "e2e_screener.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_file}"

    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(Path("frontend/app.py")),
            f"--server.port={port}",
            "--server.address=127.0.0.1",
            "--server.headless=true",
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 45.0
    ready = False
    while time.time() < deadline:
        try:
            r = httpx.get(url, timeout=2.0)
            if r.status_code == 200:
                ready = True
                break
        except Exception:
            time.sleep(0.75)

    if not ready:
        proc.terminate()
        raise RuntimeError("Streamlit server did not become ready within 45s.")

    try:
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.mark.e2e
@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]
)
def test_dashboard_screener_and_company_detail_e2e(
    page, streamlit_url: str, viewport: dict[str, int]
) -> None:
    page.set_viewport_size(viewport)
    page.goto(streamlit_url, wait_until="networkidle")

    # Dashboard loads KPIs and DEMO DATA banner
    page.get_by_text("Main Dashboard").wait_for(timeout=20000)
    page.get_by_text("DEMO DATA — NOT VERIFIED REAL MARKET DATA.").first.wait_for(timeout=15000)
    page.get_by_text("Total Listed Companies").wait_for(timeout=10000)

    # Navigate to Stock Screener via sidebar
    if viewport["width"] < 600:
        # On narrow mobile viewports, open sidebar toggle if collapsed
        toggle = page.locator('[data-testid="stSidebarCollapsedControl"] button')
        if toggle.count() > 0 and toggle.first.is_visible():
            toggle.first.click()

    page.get_by_text("Stock Screener").first.click()
    page.get_by_text("Screening Parameters & Rule Builder").wait_for(timeout=15000)

    # Click first VIEW DETAILS button on Stock Screener
    page.get_by_role("button", name="VIEW DETAILS").first.click()
    page.get_by_text("Mentor Notes (Rule-Based Evaluation)").wait_for(timeout=15000)
    page.get_by_text("Five-Year Financial History (Latest Year First)").wait_for(timeout=15000)
