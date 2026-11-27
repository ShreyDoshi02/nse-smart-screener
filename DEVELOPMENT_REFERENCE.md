# Development Reference

## Environment & Tooling
- **Python:** 3.12+
- **Package Manager:** `uv` (`pyproject.toml` + `uv.lock`)
- **Linter & Formatter:** `ruff` (`line-length = 100`, target `py312`)
- **Testing:** `pytest` + `playwright`
- **Database:** SQLite (`sqlite:///./nse_screener.db`) for local development; PostgreSQL 16 (`postgresql+psycopg://...`) via Docker/production.

## Essential Commands

```bash
# Install / sync all dependencies including dev tools
uv sync --all-groups

# Run database migrations
uv run alembic upgrade head

# Seed 120 sample companies (6 fiscal years each)
uv run python scripts/seed_db.py

# Launch Streamlit UI
uv run streamlit run frontend/app.py

# Launch FastAPI server
uv run uvicorn backend.main:app --reload --port 8000

# Run unit + integration tests
uv run pytest tests/unit tests/integration

# Run performance benchmark (2,000 companies)
uv run python scripts/benchmark_screener.py

# Lint and format
uv run ruff check . --fix
uv run ruff format .
```

## Coding Conventions
1. **Strict Separation of Concerns:** Financial math (`core/financial_calculations.py`) and screening logic (`core/screening_engine.py`) must never import `streamlit` or `sqlalchemy`.
2. **Missing Values vs Zero:** Always represent unavailable data as `None` / SQL `NULL`. Never coalesce missing debt, equity, or earnings into `0`.
3. **Provenance Mandatory:** Every metric row must carry `verification_status` (`verified`, `user_imported`, `demo`, `unavailable`) and `data_label`.
4. **No Silent Overwrites:** Spreadsheet imports validate first and require explicit confirmation before database writes.
5. **No Hardcoded Secrets:** API keys (`AI_API_KEY`, `SECRET_KEY`, `DATABASE_URL`) are loaded exclusively via `core/config.py` / `.env`.

