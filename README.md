# NSE Smart Screener

**AI-Assisted Indian Equity Research & Fundamental Financial Screening Platform**

> **Disclaimer:** NSE Smart Screener is an educational fundamental-analysis and decision-support tool. It is **not** a stock prediction engine, investment advisory service, or automated trading system. All built-in sample records are explicitly labeled **`DEMO DATA — NOT VERIFIED REAL MARKET DATA.`**

---

## Features

1. **Main Dashboard:** Live database-driven KPIs, Top 20 qualifying companies, sector & market-cap distributions, ROE and growth comparisons, and recent screening/import history.
2. **Stock Screener:** Multi-factor fundamental filters (ROE + 3Y/5Y consistency, ROCE, Debt/Equity with zero-debt vs missing distinction, PE with negative-earnings guard, 3Y/5Y Sales & Profit CAGR, Market Cap in `₹ Cr`, Sector/Industry/Search), `AND`/`OR` logic, dynamic condition builder, Saved Screeners CRUD, CSV/Excel export, and `<2s` execution on 2,000+ rows.
3. **Company Detail Analysis:** Latest-first 5-year financial table (no fabricated values), 6 interactive Plotly charts, full data provenance, and deterministic rule-based **Mentor Notes** explaining exact pass/fail criteria.
4. **Excel / CSV Import & Validation:** Upload `.xlsx`, `.xls`, or `.csv`, map columns, validate types/missing values/duplicates, preview before committing, and never overwrite existing records silently.
5. **Excel-to-Python Comparison:** Upload the mentor's original Excel screening file, compare matched/missing companies, calculation differences, and pass/fail decision differences, and export a multi-sheet discrepancy report.
6. **Financial Data Management & Provenance:** Strict separation between Demo, User-Imported, Verified, and Unavailable data, plus modular adapters for future official NSE/BSE/licensed feeds.
7. **Configurable Calculation Engine:** Separate `core/financial_calculations.py` module with configurable ROE denominator, ROCE Capital Employed convention, consistency rules, and unit normalization.
8. **Smart Financial Assistant (Optional AI):** Works 100% offline without an API key via deterministic rule-based explanations, or connects to OpenAI/Gemini via environment variables using strictly verified app data.

---

## Technology Stack

- **Language:** Python 3.12+
- **Frontend:** Streamlit + Custom CSS + Plotly
- **Backend API:** FastAPI + Pydantic v2
- **Financial Engine:** Pandas + NumPy
- **Database:** SQLAlchemy 2.x + Alembic (PostgreSQL primary, SQLite local dev fallback)
- **Spreadsheets:** OpenPyXL + xlrd
- **Quality & Ops:** `uv`, Pytest, Ruff, Playwright, Docker, GitHub Actions

---

## Quick Start (Local Development)

### 1. Prerequisites
- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/)
- Git

### 2. Installation
```bash
git clone <repo-url>
cd "NSE Screener"
uv sync --all-groups
cp .env.example .env
```

### 3. Database Initialization & Seeding
```bash
uv run alembic upgrade head
uv run python scripts/seed_db.py
```

### 4. Run the Application
Start the Streamlit UI (automatically initializes SQLite & seeds 120 demo companies on first run):
```bash
uv run streamlit run frontend/app.py
```

Optional — start the FastAPI REST backend:
```bash
uv run uvicorn backend.main:app --reload --port 8000
```

---

## Running Tests & Quality Checks

```bash
# Unit & integration tests
uv run pytest tests/unit tests/integration

# Linting & formatting
uv run ruff check .
uv run ruff format --check .

# 2,000-company screening performance benchmark
uv run python scripts/benchmark_screener.py

# Playwright E2E tests (requires Chromium installed via `uv run playwright install chromium`)
uv run pytest tests/e2e -m e2e
```

---

## Importing Financial Data & Excel Comparison

1. Navigate to **Excel Import** in the sidebar.
2. Upload `.xlsx`, `.xls`, or `.csv` and select the sheet if applicable.
3. Review auto-detected column mappings, currency unit (`₹ Cr` / `₹ Lakhs`), and statement scope (`Consolidated` / `Standalone`).
4. Inspect validation warnings, missing values, and duplicate checks in the preview table.
5. Click **Confirm & Import to Database** (existing records are never overwritten without explicit opt-in).
6. Use **Excel Comparison** to upload the mentor's original Excel screening results and download a multi-sheet discrepancy workbook.

---

## Deployment (Docker + PostgreSQL)

```bash
docker compose up --build -d
```
- Streamlit UI: `http://localhost:8501`
- FastAPI API & Swagger Docs: `http://localhost:8000/docs`

---

## Known Limitations

- Built-in 120-company 6-year dataset is synthetic (`DEMO DATA — NOT VERIFIED REAL MARKET DATA.`).
- Live NSE/BSE market feeds are modular adapter placeholders; real company data should be imported via verified spreadsheets or future licensed APIs without scraping or bypassing access controls.
- Banking/Financial Services companies do not report conventional industrial EBIT/ROCE; these fields are intentionally left `Unavailable` unless provided.

