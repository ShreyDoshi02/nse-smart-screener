# NSE Smart Screener — Task List

**Current Stage:** Completed MVP + Kinetic Visuals + Permanent Zero-Cost Market Data Integration

## Completed
- [x] Workspace inspection, Git checkpoint (`checkpoint-before-data-integration`), and requirement analysis
- [x] Core financial & screening engine (`core/`) + 120-company 6Y Demo Dataset
- [x] Normalized SQLAlchemy 2.x schema + Alembic migrations (`2279b3299bc4`, `e3cfe4eb4758`)
- [x] FastAPI REST API + 9-page Streamlit Dark Obsidian Glass HUD UI with kinetic motion
- [x] Removed visible "3D" / "3D model" text labels from UI while keeping visuals intact
- [x] Official NSE Company Master integration (`EQUITY_L.csv`: 2,636 listed NSE companies)
- [x] Official NSE Market Data MCP client (`cmmkt/mcp` Delayed 1–3 min quotes; `bhavcopy/cm/mcp` EOD OHLCV & corporate actions)
- [x] Optional Private Upstox Standard API adapter (disabled by default; zero cost)
- [x] Strict Zero-Hallucination data classifications (`VERIFIED`, `CALCULATED`, `UNVERIFIED`, `DEMO`), Quality Report & 6-layer Coverage Matrix
- [x] Local update schedule state inspector (`core/local_scheduler.py`)
- [x] `ZERO_COST_POLICY.md` created and verified
- [x] Staged integration tests (`20 -> 100 -> 500 -> 1,100` companies) and 29-test Pytest suite passing
- [x] Live DB synced with 2,636 NSE equities, 1,225 delayed MCP quotes, and 610 EOD OHLCV bars

## Optional / Post-MVP Follow-ups
- [ ] Import official NSE/BSE annual & quarterly financial filing spreadsheets via **Excel Import** to populate `VERIFIED` 5-year financials
- [ ] Run Playwright E2E browser tests (`uv run playwright install chromium && uv run pytest tests/e2e -m e2e`)
- [ ] Push local Git repository to GitHub
