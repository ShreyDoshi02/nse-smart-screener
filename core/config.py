"""Application configuration and configurable financial formula conventions."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEMO_DATA_LABEL = "DEMO DATA — NOT VERIFIED REAL MARKET DATA."


class FormulaConfig(BaseModel):
    """Configurable financial calculation and screening conventions.

    Allows the mentor to align Python calculations with existing Excel sheets.
    """

    roe_method: Literal["average_equity", "closing_equity"] = "average_equity"
    roe_year1_fallback_to_closing: bool = True
    roce_capital_employed_method: Literal[
        "net_assets_then_equity_debt",
        "net_assets",
        "equity_plus_debt",
    ] = "net_assets_then_equity_debt"
    consistency_rule: Literal["all_years", "average", "n_minus_1"] = "all_years"
    preferred_statement_type: Literal["consolidated", "standalone"] = "consolidated"
    cagr_allow_negative_base: bool = False
    pe_source_preference: Literal["calculated_then_reported", "reported_then_calculated"] = (
        "calculated_then_reported"
    )
    currency_unit: str = "INR_CR"
    currency_display: str = "₹ Cr"


class AppSettings(BaseSettings):
    """Runtime settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development", alias="APP_ENV")
    app_name: str = Field(default="NSE Smart Screener", alias="APP_NAME")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    database_url: str = Field(default="sqlite:///./nse_screener.db", alias="DATABASE_URL")
    api_base_url: str = Field(default="http://127.0.0.1:8000", alias="API_BASE_URL")
    secret_key: str = Field(
        default="dev-only-insecure-secret-change-in-production",
        alias="SECRET_KEY",
    )
    max_upload_size_mb: int = Field(default=20, alias="MAX_UPLOAD_SIZE_MB")

    # Optional AI provider configuration (never required for core functionality)
    ai_provider: Literal["none", "openai", "gemini"] = Field(default="none", alias="AI_PROVIDER")
    ai_api_key: str = Field(default="", alias="AI_API_KEY")
    ai_model: str = Field(default="", alias="AI_MODEL")
    ai_timeout_seconds: int = Field(default=20, alias="AI_TIMEOUT_SECONDS")

    # Optional private Upstox Standard Developer API token (never required; never billed)
    upstox_access_token: str = Field(default="", alias="UPSTOX_ACCESS_TOKEN")
    upstox_enabled: bool = Field(default=False, alias="UPSTOX_ENABLED")


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    """Return cached application settings instance."""
    return AppSettings()
