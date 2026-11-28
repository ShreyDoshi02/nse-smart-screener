"""Modular market data provider interfaces and zero-cost official adapters.

All real market data adapters must use free, permitted official sources or
manual filing uploads. Never scrape aggressively or bypass CAPTCHAs, rate limits,
or access controls. Never introduce paid APIs or subscriptions.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from integrations.market_data.upstox_adapter import UpstoxPrivateAdapter


@dataclass(frozen=True)
class ProviderCapabilities:
    """Declares what a financial data provider supports and its zero-cost status."""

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
        """Fetch historical fundamental records if supported."""


class NSEEquityMasterProvider(MarketDataProvider):
    """Official NSE EQUITY_L.csv master list (2,600+ listed NSE companies)."""

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_name="NSE Official Equity Master (EQUITY_L.csv)",
            source_type="nse_master",
            supports_live_prices=False,
            supports_fundamentals=False,
            requires_api_key=False,
            is_available=True,
            status_note="Active (₹0 Free) — Official NSE CSV for 2,600+ symbols, ISINs, and listing dates.",
        )

    def fetch_company_fundamentals(self, nse_symbol: str) -> list[dict[str, Any]]:
        return []


class NSEMarketMCPProvider(MarketDataProvider):
    """Official NSE Market Data MCP (Delayed 1-3 min quotes & 5Y Bhavcopy OHLCV)."""

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_name="NSE Official Market Data MCP (Delayed / EOD)",
            source_type="nse_mcp",
            supports_live_prices=False,  # Strictly Delayed 1-3 min / EOD, never false LIVE
            supports_fundamentals=False,
            requires_api_key=False,
            is_available=True,
            status_note=(
                "Active (₹0 Free) — https://mcp.nseindia.in/cmmkt/mcp (Delayed 1-3 min) & "
                "bhavcopy/cm/mcp (5Y EOD OHLCV & corporate actions)."
            ),
        )

    def fetch_company_fundamentals(self, nse_symbol: str) -> list[dict[str, Any]]:
        return []


class OfficialFilingsAndSpreadsheetProvider(MarketDataProvider):
    """Official NSE/BSE filings & user-uploaded .xlsx / .xls / .csv statements."""

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_name="NSE/BSE Official Filings & Spreadsheet Import",
            source_type="nse_bse_filing",
            supports_live_prices=False,
            supports_fundamentals=True,
            requires_api_key=False,
            is_available=True,
            status_note=(
                "Active (₹0 Free) — Verified annual & quarterly statements imported via "
                "Excel/CSV Import with source document provenance."
            ),
        )

    def fetch_company_fundamentals(self, nse_symbol: str) -> list[dict[str, Any]]:
        raise NotImplementedError("Import official filing spreadsheets via Module 4 Excel Import.")


class UpstoxOptionalProvider(MarketDataProvider):
    """Optional private Upstox Standard Developer API adapter (free tier, disabled by default)."""

    def capabilities(self) -> ProviderCapabilities:
        st = UpstoxPrivateAdapter().status()
        return ProviderCapabilities(
            provider_name="Upstox Standard API (Optional Private)",
            source_type="upstox_private",
            supports_live_prices=st.enabled,
            supports_fundamentals=False,
            requires_api_key=True,
            is_available=st.enabled,
            status_note=st.note,
        )

    def fetch_company_fundamentals(self, nse_symbol: str) -> list[dict[str, Any]]:
        return []


class DemoDatasetProvider(MarketDataProvider):
    """Built-in synthetic demonstration dataset provider (testing only)."""

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_name="NSE Smart Screener Demo Generator",
            source_type="demo",
            supports_live_prices=False,
            supports_fundamentals=True,
            requires_api_key=False,
            is_available=True,
            status_note="Testing Only — Synthetic sample dataset (excluded from Verified Screening Mode).",
        )

    def fetch_company_fundamentals(self, nse_symbol: str) -> list[dict[str, Any]]:
        return []


def list_registered_providers() -> list[ProviderCapabilities]:
    """Return capabilities for all registered zero-cost market data adapters."""
    providers: list[MarketDataProvider] = [
        NSEEquityMasterProvider(),
        NSEMarketMCPProvider(),
        OfficialFilingsAndSpreadsheetProvider(),
        UpstoxOptionalProvider(),
        DemoDatasetProvider(),
    ]
    return [p.capabilities() for p in providers]
