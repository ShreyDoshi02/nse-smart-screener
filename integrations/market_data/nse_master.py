"""Official NSE Equity Master CSV downloader (EQUITY_L.csv).

Source: https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv
Cost: Free / Public official exchange file (no API key, no subscription).
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime

import httpx

NSE_EQUITY_MASTER_URLS = [
    "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
    "https://archives.nseindia.com/content/equities/EQUITY_L.csv",
]

_DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "text/csv,text/plain,*/*",
}


@dataclass(frozen=True)
class NSEMasterRecord:
    """Normalized listed company record from official NSE EQUITY_L.csv."""

    nse_symbol: str
    company_name: str
    series: str
    listing_date: date | None
    isin: str | None
    face_value: float | None


def _parse_nse_date(raw: str | None) -> date | None:
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_nse_equity_csv(csv_text: str) -> list[NSEMasterRecord]:
    """Parse NSE EQUITY_L.csv text cleanly into NSEMasterRecord objects."""
    reader = csv.DictReader(io.StringIO(csv_text))
    records: list[NSEMasterRecord] = []
    seen_symbols: set[str] = set()

    for row in reader:
        # NSE CSV headers sometimes carry leading whitespace (e.g., " ISIN NUMBER")
        clean = {
            str(k).strip().upper(): ("" if v is None else str(v).strip()) for k, v in row.items()
        }
        symbol = clean.get("SYMBOL", "").upper()
        if not symbol or symbol in seen_symbols:
            continue
        seen_symbols.add(symbol)

        name = clean.get("NAME OF COMPANY") or symbol
        series = clean.get("SERIES") or "EQ"
        isin = clean.get("ISIN NUMBER") or None
        listing_dt = _parse_nse_date(clean.get("DATE OF LISTING"))
        fv_raw = clean.get("FACE VALUE", "")
        try:
            face_val = float(fv_raw) if fv_raw else None
        except ValueError:
            face_val = None

        records.append(
            NSEMasterRecord(
                nse_symbol=symbol,
                company_name=name,
                series=series,
                listing_date=listing_dt,
                isin=isin,
                face_value=face_val,
            )
        )
    return records


def fetch_nse_equity_master(*, timeout_seconds: float = 20.0) -> tuple[list[NSEMasterRecord], str]:
    """Download and parse official NSE EQUITY_L.csv with fallback archive URL.

    Returns ``(records, source_url_used)``.
    """
    last_exc: Exception | None = None
    for url in NSE_EQUITY_MASTER_URLS:
        try:
            with httpx.Client(timeout=timeout_seconds, follow_redirects=True) as client:
                resp = client.get(url, headers=_DEFAULT_HEADERS)
                resp.raise_for_status()
                records = parse_nse_equity_csv(resp.text)
                if records:
                    return records, url
        except Exception as exc:
            last_exc = exc
            continue
    raise RuntimeError(f"Failed to download NSE EQUITY_L.csv from official archives: {last_exc}")
