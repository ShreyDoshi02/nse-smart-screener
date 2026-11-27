# Project Architecture — NSE Smart Screener

## 1. High-Level System Architecture

NSE Smart Screener follows a 4-layer modular architecture designed for financial auditability, offline reliability, and clean maintainability:

1. **Core Domain Layer (`core/`):** Pure Python + Pandas/NumPy functions with zero UI or DB dependencies (`config.py`, `financial_calculations.py`, `screening_engine.py`, `validation.py`, `explanation_engine.py`, `excel_io.py`).
2. **Persistence Layer (`database/`):** Normalized 12-table SQLAlchemy 2.x schema (`models.py`, `connection.py`) and Alembic migrations (`migrations/`). Supports PostgreSQL in production and SQLite in local dev.
3. **Service & API Layer (`backend/`):** Transactional database services (`screener_service.py`, `import_service.py`) plus FastAPI REST endpoints (`main.py`, `api/routes.py`, `schemas/api_schemas.py`).
4. **Presentation & Integrations (`frontend/`, `integrations/`):**
   - Streamlit institutional UI (`app.py`, `pages/`, `components/`, `styles/`) with Plotly visualizations.
   - Modular market data provider interfaces (`integrations/market_data/base.py`) and optional Smart Financial Assistant (`integrations/ai/assistant.py`).

## 2. Database Design (12 Normalized Tables)

- `companies`: Listed entities keyed by `nse_symbol`, tracking `previous_symbols` for symbol changes.
- `financial_years`: Canonical fiscal year dimensions (`FY21`–`FY26`).
- `data_sources`: Provenance registry (`demo`, `user_import`, `nse_filing`, `bse_filing`, `licensed_api`).
- `imported_files`: SHA-256 hashed upload metadata, column mappings, and validation summaries.
- `financial_metrics`: Normalized annual financial line items (`company_id`, `financial_year_id`, `statement_type`, `metric_name`, `source_id`), storing `NULL` when unavailable, `unit`, `is_reported`, and `verification_status`.
- `market_data`: Latest market cap, market price, and reported PE snapshots.
- `screening_strategies` & `screening_conditions`: Saved AND/OR strategies and rule thresholds.
- `screening_results`: Timestamped run snapshots storing passed/failed/missing reasons.
- `data_quality_logs`: Validation warnings, missing-value alerts, and anomalies.
- `users`: User accounts with Argon2 password hashes.
- `audit_logs`: Immutable action log for imports, strategy updates, and seeding.

## 3. Financial Calculation Flow

1. `load_company_screening_inputs` bulk-loads active companies, fiscal years, metrics (preferring `verified > user_imported > demo` and configurable `consolidated` vs `standalone` scope), and latest market snapshots.
2. `compute_company_five_year_metrics` processes chronological records (oldest -> newest) using `FormulaConfig`:
   - **ROE:** `(Net Profit / Average Shareholders' Equity) * 100` (closing equity fallback for Year 1, configurable to closing equity for all years).
   - **ROCE:** `(EBIT / Capital Employed) * 100` (`Total Assets - Current Liabilities` if available, else `Equity + Total Debt`).
   - **Debt/Equity:** `Total Debt / Shareholders' Equity` (`0.0` valid for zero debt; `None` if missing or equity <= 0).
   - **PE:** `Market Price / EPS` (or `Market Cap / Net Profit`), returning `None` for negative/zero earnings.
   - **CAGRs:** `((End / Begin) ^ (1 / n) - 1) * 100`, returning `None` if beginning or ending value <= 0.
3. `run_screening` evaluates `AND` / `OR` condition lists plus 3Y/5Y historical consistency checks in under 50ms for 2,000 companies.

## 4. AI Integration & Safety Flow

- `build_assistant_context` serializes strictly verified DB figures, 5Y records, and deterministic `mentor_notes` into JSON.
- If `AI_PROVIDER=none` or `AI_API_KEY` is blank (default), `SmartFinancialAssistant` uses `_deterministic_answer` for 100% offline operation.
- When an LLM provider is configured via `.env`, system prompts forbid inventing numbers, altering pass/fail decisions, or issuing buy/sell advice, and automatically fall back to deterministic mode on network/API failure.

