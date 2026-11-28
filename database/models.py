"""Normalized relational schema for NSE Smart Screener."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.connection import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Company(Base):
    """1. Listed Indian companies tracked by NSE symbol, ISIN, and symbol history."""

    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nse_symbol: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    previous_symbols: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    isin: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    sector: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    industry: Mapped[str] = mapped_column(String(120), nullable=False, default="Unclassified")
    market_cap_category: Mapped[str] = mapped_column(
        String(32), nullable=False, default="Mid Cap", index=True
    )
    reporting_currency: Mapped[str] = mapped_column(String(16), nullable=False, default="INR")
    series: Mapped[str | None] = mapped_column(String(10), nullable=True, default="EQ")
    listing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    face_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    listing_status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    data_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    last_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    metrics: Mapped[list[FinancialMetric]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    market_snapshots: Mapped[list[MarketData]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    historical_prices: Mapped[list[HistoricalPrice]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )


class FinancialYear(Base):
    """2. Fiscal year reference dimension (e.g., FY21..FY26)."""

    __tablename__ = "financial_years"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fy_label: Mapped[str] = mapped_column(String(16), unique=True, nullable=False, index=True)
    fy_end_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class DataSource(Base):
    """3. Data provenance sources (Demo, Official NSE/BSE, User Import, Optional Private Adapter)."""

    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    base_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class User(Base):
    """11. Application users (passwords stored strictly as Argon2 hashes)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="analyst")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ImportedFile(Base):
    """8. Audit trail for user-uploaded Excel/CSV/Filing spreadsheets."""

    __tablename__ = "imported_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="confirmed")
    column_mapping: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    validation_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class FinancialMetric(Base):
    """3. Normalized historical annual & quarterly financial line items with full provenance."""

    __tablename__ = "financial_metrics"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "financial_year_id",
            "statement_type",
            "statement_period",
            "period_label",
            "metric_name",
            "source_id",
            name="uq_company_fy_stmt_period_metric_src",
        ),
        Index(
            "ix_fm_company_fy_stmt",
            "company_id",
            "financial_year_id",
            "statement_type",
            "statement_period",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    financial_year_id: Mapped[int] = mapped_column(
        ForeignKey("financial_years.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    imported_file_id: Mapped[int | None] = mapped_column(
        ForeignKey("imported_files.id", ondelete="SET NULL"), nullable=True
    )
    statement_type: Mapped[str] = mapped_column(String(20), nullable=False, default="consolidated")
    statement_period: Mapped[str] = mapped_column(String(16), nullable=False, default="annual")
    period_label: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    metric_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    metric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="INR_CR")
    is_reported: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="demo", index=True
    )
    data_label: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    source_document: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reporting_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    retrieval_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    company: Mapped[Company] = relationship(back_populates="metrics")
    financial_year: Mapped[FinancialYear] = relationship()
    source: Mapped[DataSource] = relationship()


class MarketData(Base):
    """4. Latest delayed/EOD market quote snapshots (never labeled LIVE when delayed)."""

    __tablename__ = "market_data"
    __table_args__ = (
        UniqueConstraint(
            "company_id", "as_of_date", "source_id", name="uq_market_company_date_src"
        ),
        Index("ix_md_company_date", "company_id", "as_of_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    market_cap_cr: Mapped[float | None] = mapped_column(Float, nullable=True)
    market_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    previous_close: Mapped[float | None] = mapped_column(Float, nullable=True)
    open_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    high_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    low_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    pct_change: Mapped[float | None] = mapped_column(Float, nullable=True)
    fifty_two_week_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    fifty_two_week_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    pe_reported: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_status: Mapped[str] = mapped_column(String(24), nullable=False, default="Unavailable")
    delay_note: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="demo")
    data_label: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    market_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    retrieval_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    company: Mapped[Company] = relationship(back_populates="market_snapshots")
    source: Mapped[DataSource] = relationship()


class HistoricalPrice(Base):
    """13. Daily End-of-Day OHLCV historical prices from official NSE Bhavcopy MCP."""

    __tablename__ = "historical_prices"
    __table_args__ = (
        UniqueConstraint("company_id", "trade_date", "source_id", name="uq_hist_company_date_src"),
        Index("ix_hp_company_date", "company_id", "trade_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    open_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    high_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    low_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    close_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    prev_close: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    traded_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_status: Mapped[str] = mapped_column(String(24), nullable=False, default="End of Day")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="verified")
    retrieval_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    company: Mapped[Company] = relationship(back_populates="historical_prices")
    source: Mapped[DataSource] = relationship()


class IngestionJob(Base):
    """14. Checkpointed local data ingestion and schedule tracking."""

    __tablename__ = "ingestion_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="running")
    records_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_inserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    checkpoint_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ScreeningStrategy(Base):
    """5. Saved custom screening strategies."""

    __tablename__ = "screening_strategies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    logical_operator: Mapped[str] = mapped_column(String(8), nullable=False, default="AND")
    formula_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    metadata_filters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    conditions: Mapped[list[ScreeningCondition]] = relationship(
        back_populates="strategy",
        cascade="all, delete-orphan",
        order_by="ScreeningCondition.order_index",
    )


class ScreeningCondition(Base):
    """6. Individual filter conditions belonging to a saved screening strategy."""

    __tablename__ = "screening_conditions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    strategy_id: Mapped[int] = mapped_column(
        ForeignKey("screening_strategies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    metric_key: Mapped[str] = mapped_column(String(64), nullable=False)
    operator: Mapped[str] = mapped_column(String(24), nullable=False)
    threshold_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    threshold_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    lookback_years: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    missing_policy: Mapped[str] = mapped_column(String(16), nullable=False, default="fail")
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    strategy: Mapped[ScreeningStrategy] = relationship(back_populates="conditions")


class ScreeningResult(Base):
    """7. Persisted screening run results for dashboard history and traceability."""

    __tablename__ = "screening_results"
    __table_args__ = (Index("ix_sr_strategy_time", "strategy_id", "run_timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    strategy_id: Mapped[int | None] = mapped_column(
        ForeignKey("screening_strategies.id", ondelete="SET NULL"), nullable=True
    )
    strategy_name: Mapped[str] = mapped_column(String(120), nullable=False)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    matched_conditions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    failed_conditions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    missing_conditions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    snapshot_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    run_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    company: Mapped[Company] = relationship()


class DataQualityLog(Base):
    """10. Validation, missing-value, and anomaly logs for financial data governance."""

    __tablename__ = "data_quality_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    imported_file_id: Mapped[int | None] = mapped_column(
        ForeignKey("imported_files.id", ondelete="SET NULL"), nullable=True
    )
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"), nullable=True
    )
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="WARNING")
    issue_type: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AuditLog(Base):
    """12. System-wide audit trail for strategy edits, imports, and configuration changes."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
