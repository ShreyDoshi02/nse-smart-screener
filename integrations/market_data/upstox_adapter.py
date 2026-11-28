"""Optional Private Upstox Standard Developer API Adapter.

Documentation: https://upstox.com/developer/api-documentation/
Strict Zero-Cost & Privacy Rules:
- Completely optional: disabled by default and never required to run the app.
- Only active if the user sets UPSTOX_ENABLED=true and provides their own free
  private UPSTOX_ACCESS_TOKEN via environment variables.
- Never exposes private Upstox credentials or requires a paid subscription.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from core.config import AppSettings, get_settings

UPSTOX_API_BASE = "https://api.upstox.com/v2"


@dataclass(frozen=True)
class UpstoxStatus:
    configured: bool
    enabled: bool
    note: str


class UpstoxPrivateAdapter:
    """Optional private adapter for Upstox free Standard Developer API."""

    def __init__(self, settings: AppSettings | None = None) -> None:
        self.settings = settings or get_settings()

    def status(self) -> UpstoxStatus:
        has_token = bool(self.settings.upstox_access_token.strip())
        if not self.settings.upstox_enabled:
            return UpstoxStatus(
                configured=has_token,
                enabled=False,
                note="Disabled (optional private adapter — not needed for NSE Smart Screener).",
            )
        if not has_token:
            return UpstoxStatus(
                configured=False,
                enabled=False,
                note="UPSTOX_ENABLED=true but UPSTOX_ACCESS_TOKEN is not set.",
            )
        return UpstoxStatus(
            configured=True,
            enabled=True,
            note="Enabled for private single-user session (Standard Free API, 50 req/s cap).",
        )

    def fetch_market_quotes(self, instrument_keys: list[str]) -> dict[str, Any]:
        """Fetch quotes for up to 500 instruments per Upstox documented limit."""
        st_info = self.status()
        if not st_info.enabled:
            raise RuntimeError(st_info.note)
        if not instrument_keys:
            return {}
        keys_param = ",".join(instrument_keys[:500])
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.settings.upstox_access_token}",
        }
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(
                f"{UPSTOX_API_BASE}/market-quote/quotes",
                headers=headers,
                params={"instrument_key": keys_param},
            )
            resp.raise_for_status()
            return resp.json()
