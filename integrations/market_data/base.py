"""Modular market data provider interfaces and compliant future-source stubs.

All real market data adapters must prioritize official filings or licensed APIs.
Never scrape aggressively or bypass CAPTCHAs, rate limits, or access controls.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class ProviderCapabilities:
    """Declares what a financial data provider supports."""

    provider_name: str
    source_type: str
    supports_live_prices: bool
    supports_fundamentals: bool
    requires_api_key: bool
    is_available: bool
    status_note: str


class MarketDataProvider(ABC):
    """Abstract base interface for market and fundamental data sources."""

    @abstractmethod
    def capabilities(self) -> ProviderCapabilities:
        """Describe provider status and capabilities."""

    @abstractmethod
    def fetch_company_fundamentals(self, nse_symbol: str) -> list[dict[str, Any]]:
        """Fetch historical fundamental records if supported, else raise NotImplementedError."""


class DemoDatasetProvider(MarketDataProvider):
    """Built-in synthetic demonstration dataset provider (120 NSE sample companies)."""

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_name="NSE Smart Screener Demo Generator",
            source_type="demo",
            supports_live_prices=False,
            supports_fundamentals=True,
            requires_api_key=False,
            is_available=True,
            status_note="Active — Synthetic 120-company 6Y dataset (DEMO DATA only).",
        )

    def fetch_company_fundamentals(self, nse_symbol: str) -> list[dict[str, Any]]:
        return []


class ManualSpreadsheetProvider(MarketDataProvider):
    """User-uploaded .xlsx / .xls / .csv financial data ingestion adapter."""

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_name="Manual Excel / CSV Upload",
            source_type="user_import",
            supports_live_prices=False,
            supports_fundamentals=True,
            requires_api_key=False,
            is_available=True,
            status_note="Active — Primary verified workflow via Module 4 Excel Import.",
        )

    def fetch_company_fundamentals(self, nse_symbol: str) -> list[dict[str, Any]]:
        raise NotImplementedError("Manual uploads are ingested through Excel Import service.")


class NSEOfficialFilingsAdapter(MarketDataProvider):
    """Placeholder adapter for future official NSE corporate filings integration."""

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_name="NSE Corporate Filings (Official)",
            source_type="nse_filing",
            supports_live_prices=False,
            supports_fundamentals=True,
            requires_api_key=False,
            is_available=False,
            status_note=(
                "Planned — Use official XBRL/filing feeds or manual Excel import. "
                "Automated scraping or access-control bypass is intentionally disabled."
            ),
        )

    def fetch_company_fundamentals(self, nse_symbol: str) -> list[dict[str, Any]]:
        raise NotImplementedError(
            "Direct NSE web scraping is disabled. Upload official filing spreadsheets via Excel Import."
        )


class BSEOfficialFilingsAdapter(MarketDataProvider):
    """Placeholder adapter for future official BSE corporate filings integration."""

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_name="BSE Corporate Filings (Official)",
            source_type="bse_filing",
            supports_live_prices=False,
            supports_fundamentals=True,
            requires_api_key=False,
            is_available=False,
            status_note="Planned — Connect licensed or official BSE filing feed when configured.",
        )

    def fetch_company_fundamentals(self, nse_symbol: str) -> list[dict[str, Any]]:
        raise NotImplementedError("BSE automated adapter is not configured; use Excel Import.")


class LicensedMarketFeedAdapter(MarketDataProvider):
    """Placeholder adapter for licensed third-party fundamental & price APIs."""

    def __init__(self, api_key: str = "", last_checked: datetime | None = None) -> None:
        self._api_key = api_key
        self._last_checked = last_checked

    def capabilities(self) -> ProviderCapabilities:
        configured = bool(self._api_key.strip())
        return ProviderCapabilities(
            provider_name="Licensed Third-Party Financial API",
            source_type="licensed_api",
            supports_live_prices=configured,
            supports_fundamentals=configured,
            requires_api_key=True,
            is_available=configured,
            status_note=(
                "Configured"
                if configured
                else "Not configured — Set licensed provider credentials via environment variables."
            ),
        )

    def fetch_company_fundamentals(self, nse_symbol: str) -> list[dict[str, Any]]:
        raise NotImplementedError("No licensed third-party provider endpoint is bound yet.")


def list_registered_providers() -> list[ProviderCapabilities]:
    """Return capabilities for all registered market data adapters."""
    providers: list[MarketDataProvider] = [
        DemoDatasetProvider(),
        ManualSpreadsheetProvider(),
        NSEOfficialFilingsAdapter(),
        BSEOfficialFilingsAdapter(),
        LicensedMarketFeedAdapter(),
    ]
    return [p.capabilities() for p in providers]
