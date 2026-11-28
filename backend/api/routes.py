"""FastAPI REST API routes for NSE Smart Screener."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.schemas.api_schemas import (
    AssistantAskRequest,
    RunScreenRequest,
    StrategyCreateRequest,
    StrategyRenameRequest,
)
from backend.services.import_service import commit_validated_import
from backend.services.ingestion_service import get_data_quality_report
from backend.services.screener_service import (
    delete_strategy,
    execute_and_optionally_persist_screening,
    get_company_detail,
    get_dashboard_summary,
    list_strategies,
    rename_strategy,
    save_strategy,
    strategy_model_to_spec,
)
from core.config import get_settings
from core.excel_io import read_tabular_file
from core.explanation_engine import build_assistant_context
from core.local_scheduler import get_local_schedule_status
from core.screening_engine import (
    ScreeningStrategySpec,
    default_screening_strategy,
    screening_outcomes_to_rows,
)
from core.validation import (
    suggest_column_mapping,
    validate_mapped_dataframe,
    validate_upload_file_metadata,
)
from database.connection import get_db
from database.models import Company, ScreeningStrategy
from integrations.ai.assistant import SmartFinancialAssistant
from integrations.market_data.base import list_registered_providers

router = APIRouter(prefix="/api/v1", tags=["NSE Smart Screener"])


@router.get("/dashboard")
def api_dashboard(db: Session = Depends(get_db)) -> dict:
    summary = get_dashboard_summary(db)
    return {
        "kpis": summary["kpis"],
        "active_strategy_name": summary["active_strategy_name"],
        "top_20_passing": screening_outcomes_to_rows(summary["top_20_passing"]),
        "sector_distribution": summary["sector_distribution"],
        "mcap_distribution": summary["mcap_distribution"],
        "recent_runs": summary["recent_runs"],
        "recent_imports": summary["recent_imports"],
    }


@router.get("/companies")
def api_list_companies(
    search: str = Query(default=""),
    sector: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=2000),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(Company).where(Company.is_active.is_(True))
    if sector:
        stmt = stmt.where(Company.sector == sector)
    if search.strip():
        pat = f"%{search.strip()}%"
        stmt = stmt.where((Company.nse_symbol.ilike(pat)) | (Company.company_name.ilike(pat)))
    rows = db.scalars(stmt.order_by(Company.nse_symbol).limit(limit)).all()
    return [
        {
            "id": c.id,
            "nse_symbol": c.nse_symbol,
            "company_name": c.company_name,
            "sector": c.sector,
            "industry": c.industry,
            "market_cap_category": c.market_cap_category,
        }
        for c in rows
    ]


@router.get("/companies/{symbol}")
def api_company_detail(symbol: str, db: Session = Depends(get_db)) -> dict:
    detail = get_company_detail(db, symbol)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Company {symbol!r} not found.")
    return {
        "company": detail["company"],
        "five_year_latest_first": detail["five_year_latest_first"],
        "mentor_notes": detail["mentor_notes"],
        "sales_cagr_3y": detail["computed"].sales_cagr_3y,
        "sales_cagr_5y": detail["computed"].sales_cagr_5y,
        "profit_cagr_3y": detail["computed"].profit_cagr_3y,
        "profit_cagr_5y": detail["computed"].profit_cagr_5y,
        "provenance_count": len(detail["provenance_records"]),
    }


@router.post("/screen")
def api_run_screen(req: RunScreenRequest, db: Session = Depends(get_db)) -> dict:
    batch = execute_and_optionally_persist_screening(
        db,
        req.strategy,
        strategy_id=req.strategy_id,
        persist_run=req.persist_run,
    )
    return {
        "strategy_name": batch.strategy_name,
        "total_evaluated": batch.total_evaluated,
        "passed_count": batch.passed_count,
        "failed_count": batch.failed_count,
        "insufficient_data_count": batch.insufficient_data_count,
        "elapsed_ms": batch.elapsed_ms,
        "results": screening_outcomes_to_rows(batch.outcomes),
    }


@router.get("/strategies")
def api_list_strategies(db: Session = Depends(get_db)) -> list[dict]:
    items = list_strategies(db)
    return [
        {
            "id": s.id,
            "is_default": s.is_default,
            "spec": strategy_model_to_spec(s).model_dump(),
        }
        for s in items
    ]


@router.post("/strategies")
def api_create_strategy(req: StrategyCreateRequest, db: Session = Depends(get_db)) -> dict:
    spec = ScreeningStrategySpec(
        name=req.name,
        description=req.description,
        logical_operator=req.logical_operator,  # type: ignore[arg-type]
        conditions=req.conditions,
        sectors=req.metadata_filters.get("sectors", []),
        industries=req.metadata_filters.get("industries", []),
        market_cap_categories=req.metadata_filters.get("market_cap_categories", []),
        search_query=req.metadata_filters.get("search_query", ""),
        formula_config=req.formula_config,
    )
    saved = save_strategy(db, spec)
    return {"id": saved.id, "name": saved.name}


@router.patch("/strategies/{strategy_id}")
def api_rename_strategy(
    strategy_id: int, req: StrategyRenameRequest, db: Session = Depends(get_db)
) -> dict:
    try:
        updated = rename_strategy(db, strategy_id, req.name, req.description)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": updated.id, "name": updated.name}


@router.delete("/strategies/{strategy_id}")
def api_delete_strategy(strategy_id: int, db: Session = Depends(get_db)) -> dict:
    deleted = delete_strategy(db, strategy_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Strategy not found.")
    return {"deleted": True}


@router.post("/imports/upload-and-validate")
async def api_upload_and_validate(
    file: UploadFile = File(...),
    commit: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    content = await file.read()
    ok, msg = validate_upload_file_metadata(
        file.filename or "", content, max_size_mb=settings.max_upload_size_mb
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    df, sheets = read_tabular_file(content, file.filename or "upload.csv")
    mapping = suggest_column_mapping(list(df.columns))
    report = validate_mapped_dataframe(df, mapping)

    result: dict = {
        "filename": file.filename,
        "sheets": sheets,
        "columns": list(df.columns),
        "suggested_mapping": mapping,
        "is_valid": report.is_valid,
        "total_rows": report.total_rows,
        "valid_rows_count": report.valid_rows_count,
        "duplicate_keys": report.duplicate_keys,
        "missing_value_counts": report.missing_value_counts,
        "issues": [i.__dict__ for i in report.issues[:50]],
    }
    if commit:
        if not report.is_valid:
            raise HTTPException(
                status_code=422, detail="File has validation errors; cannot commit."
            )
        result["commit_summary"] = commit_validated_import(
            db,
            filename=file.filename or "upload.csv",
            file_bytes=content,
            column_mapping=mapping,
            report=report,
        )
    return result


@router.get("/provenance/providers")
def api_list_providers() -> list[dict]:
    return [p.__dict__ for p in list_registered_providers()]


@router.get("/data-quality")
def api_data_quality(db: Session = Depends(get_db)) -> dict:
    return get_data_quality_report(db)


@router.get("/schedule-status")
def api_schedule_status(db: Session = Depends(get_db)) -> list[dict]:
    return [
        {
            "task_key": s.task_key,
            "label": s.label,
            "cadence": s.cadence_label,
            "last_success_at": s.last_success_at,
            "is_due": s.is_due,
            "status_note": s.status_note,
        }
        for s in get_local_schedule_status(db)
    ]


@router.post("/assistant/ask")
def api_assistant_ask(req: AssistantAskRequest, db: Session = Depends(get_db)) -> dict:
    ctx: dict = {"has_company_context": False}
    if req.nse_symbol:
        strat = default_screening_strategy()
        if req.strategy_id is not None:
            model = db.get(ScreeningStrategy, req.strategy_id)
            if model is not None:
                strat = strategy_model_to_spec(model)
        detail = get_company_detail(db, req.nse_symbol, strategy=strat)
        if detail is not None:
            comp = detail["company"]
            ctx = build_assistant_context(
                company_name=comp["company_name"],
                nse_symbol=comp["nse_symbol"],
                sector=comp["sector"],
                metrics=detail["computed"],
                mentor_notes=detail["mentor_notes"],
                market_cap_cr=comp["market_cap_cr"],
                verification_status=comp["verification_status"],
                data_label=comp["data_label"],
            )
    assistant = SmartFinancialAssistant()
    reply = assistant.answer(req.question, ctx)
    return {"answer": reply.answer, "mode": reply.mode, "disclaimer": reply.disclaimer}
