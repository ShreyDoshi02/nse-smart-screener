"""FastAPI application entry point for NSE Smart Screener."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.api.routes import router as v1_router
from core.config import get_settings
from data.sample.demo_dataset import seed_demo_database
from database.connection import init_db, session_scope


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure schema exists and sample demo dataset is seeded on startup."""
    init_db()
    with session_scope() as session:
        seed_demo_database(session)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Indian Equity Fundamental Research & Screening Platform API",
        lifespan=lifespan,
    )
    app.include_router(v1_router)

    @app.get("/health")
    def health_check() -> dict[str, str]:
        return {"status": "ok", "app": settings.app_name}

    return app


app = create_app()
