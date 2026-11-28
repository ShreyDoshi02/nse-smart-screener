# ZERO-COST POLICY — NSE Smart Screener

> **Mandatory Rule:** "If a service requires payment, a paid upgrade, a subscription or a paid API key, do not integrate it."

NSE Smart Screener is architected to operate **permanently at ₹0 recurring cost**, using only free official public data sources, free local storage (SQLite / local PostgreSQL), and free open-source Python packages.

---

## 1. Data Providers & Market Sources

| Provider | License / Terms | Pricing Status | API Limits | Registration Required | Credit Card Required | Auto Paid Conversion | Usage Restrictions |
|---|---|---|---|---|---|---|---|
| **NSE Official Equity Master (`EQUITY_L.csv`)** (`nsearchives.nseindia.com/content/equities/EQUITY_L.csv`) | Public exchange archive | **₹0 / Free** | Polite download (daily cadence) | No | No | No | Educational & research use; no aggressive polling |
| **NSE Official Capital Market MCP** (`https://mcp.nseindia.in/cmmkt/mcp`) | Official NSE MCP terms | **₹0 / Free** | Max 500 equities per call; ~1 min crawl refresh; throttled (`0.15s`+) | No | No | No | Delayed by 1–3 min (never labeled LIVE); informational/educational only |
| **NSE Official Bhavcopy MCP** (`https://mcp.nseindia.in/bhavcopy/cm/mcp`) | Official NSE MCP terms | **₹0 / Free** | Up to 3 months OHLCV per chunk (5Y window); throttled | No | No | No | End-of-day historical data only; SEBI educational disclaimer applies |
| **NSE / BSE Official Corporate Filings & Spreadsheet Import** | Public exchange disclosures | **₹0 / Free** | Manual file download / Excel & CSV import | No | No | No | Never scrape aggressively or bypass CAPTCHA/WAF/access controls |
| **Upstox Standard Developer API (Optional Private Adapter)** (`api.upstox.com/v2`) | Upstox Developer Terms | **₹0 / Free** (Standard API) | 50 req/s non-order; 500 keys/quote request | Yes (free Upstox user account, optional) | No | No | Disabled by default; private single-user session only; disable if pricing changes |
| **Built-in Demo Generator** (`data/sample/demo_dataset.py`) | Project-internal synthetic data | **₹0 / Free** | Offline local | No | No | No | Strictly testing only (`DEMO DATA`); excluded from Verified Screening Mode |

---

## 2. Optional AI Provider Policy

- **Default Configuration (`AI_PROVIDER=none`):** Works **100% offline at ₹0 cost** using deterministic rule-based explanations (`integrations/ai/assistant.py`).
- **No Paid AI Dependency:** OpenAI/Gemini API keys are strictly optional and never required for calculations, screening, or explanations.

---

## 3. Infrastructure & Hosting Policy

- **Database:** Local SQLite (`nse_screener.db`) or local PostgreSQL (`docker-compose.yml`) — **₹0**.
- **Caching / Scheduling:** Local database job state (`ingestion_jobs`) & local startup schedule check (`core/local_scheduler.py`) — no paid Redis cloud or paid cron SaaS.
- **Storage:** Local filesystem — **₹0**.

---

## 4. Open-Source Python Dependencies (`pyproject.toml`)

All runtime and development dependencies are free, open-source packages (no commercial licenses or paid SDKs):

| Package | License | Purpose | Pricing Status |
|---|---|---|---|
| `fastapi` | MIT | Local REST API server | Free / Open Source |
| `uvicorn` | BSD-3-Clause | ASGI server | Free / Open Source |
| `pydantic` / `pydantic-settings` | MIT | Schema & env validation | Free / Open Source |
| `sqlalchemy` | MIT | ORM & SQLite/PostgreSQL layer | Free / Open Source |
| `alembic` | MIT | Database schema migrations | Free / Open Source |
| `psycopg` | LGPL-3.0 | PostgreSQL driver | Free / Open Source |
| `pandas` | BSD-3-Clause | Tabular & financial data prep | Free / Open Source |
| `numpy` | BSD-3-Clause | Vectorized numeric calculations | Free / Open Source |
| `streamlit` | Apache-2.0 | Local web application UI | Free / Open Source |
| `plotly` | MIT | Interactive financial charts | Free / Open Source |
| `openpyxl` | MIT | `.xlsx` spreadsheet I/O | Free / Open Source |
| `xlrd` | BSD-3-Clause | Legacy `.xls` spreadsheet reading | Free / Open Source |
| `httpx` | BSD-3-Clause | HTTP/MCP client requests | Free / Open Source |
| `argon2-cffi` | MIT | Local password hashing | Free / Open Source |
| `python-multipart` | Apache-2.0 | FastAPI file upload parsing | Free / Open Source |
| `python-dotenv` | BSD-3-Clause | Local `.env` loading | Free / Open Source |
| `pytest` (dev) | MIT | Automated test runner | Free / Open Source |
| `ruff` (dev) | MIT | Linter & formatter | Free / Open Source |
| `playwright` / `pytest-playwright` (dev) | Apache-2.0 | Local browser testing | Free / Open Source |

