"""Database-backed screening, dashboard analytics, company detail, and strategy CRUD."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, joinedload

from core.config import DEMO_DATA_LABEL, FormulaConfig
from core.explanation_engine import generate_mentor_notes
from core.financial_calculations import (
    ComputedCompanyMetrics,
    YearlyFinancialInput,
    compute_company_five_year_metrics,
)
from core.screening_engine import (
    CompanyScreeningInput,
    CompanyScreeningOutcome,
    ScreeningBatchResult,
    ScreeningConditionSpec,
    ScreeningStrategySpec,
    default_screening_strategy,
    evaluate_company,
    run_screening,
)
from database.models import (
    AuditLog,
    Company,
    DataQualityLog,
    FinancialMetric,
    FinancialYear,
    HistoricalPrice,
    ImportedFile,
    MarketData,
    ScreeningCondition,
    ScreeningResult,
    ScreeningStrategy,
)


def _priority_rank(status: str) -> int:
    """Prefer verified > calculated > unverified > user_imported > demo > unavailable."""
    order = {
        "verified": 0,
        "calculated": 1,
        "unverified": 2,
        "user_imported": 3,
        "demo": 4,
        "unavailable": 5,
    }
    return order.get(status, 6)


def load_company_screening_inputs(
    session: Session,
    *,
    formula_config: FormulaConfig | None = None,
    verified_only: bool = False,
) -> tuple[list[CompanyScreeningInput], dict[int, ComputedCompanyMetrics]]:
    """Bulk-load active companies and compute 5Y annual metrics in fast SQL queries."""
    cfg = formula_config or FormulaConfig()
    companies = session.scalars(
        select(Company).where(Company.is_active.is_(True)).order_by(Company.nse_symbol)
    ).all()
    if not companies:
        return [], {}

    fy_rows = session.scalars(select(FinancialYear).order_by(FinancialYear.fy_end_year.asc())).all()
    fy_by_id = {fy.id: fy for fy in fy_rows}

    allowed_statuses = {"verified", "calculated"} if verified_only else None

    # Latest market snapshot per company
    market_stmt = select(MarketData).order_by(MarketData.as_of_date.desc(), MarketData.id.desc())
    if allowed_statuses is not None:
        market_stmt = market_stmt.where(MarketData.verification_status.in_(allowed_statuses))
    market_rows = session.scalars(market_stmt).all()
    latest_market: dict[int, MarketData] = {}
    for md in market_rows:
        existing = latest_market.get(md.company_id)
        if existing is None or _priority_rank(md.verification_status) < _priority_rank(
            existing.verification_status
        ):
            latest_market[md.company_id] = md

    # Bulk-load annual financial metrics
    metric_stmt = select(FinancialMetric).where(FinancialMetric.statement_period == "annual")
    if allowed_statuses is not None:
        metric_stmt = metric_stmt.where(FinancialMetric.verification_status.in_(allowed_statuses))
    metric_rows = session.scalars(metric_stmt).all()
    # Structure: company_id -> statement_type -> fy_id -> metric_name -> best FinancialMetric
    grouped: dict[int, dict[str, dict[int, dict[str, FinancialMetric]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(dict))
    )
    for m in metric_rows:
        cur = grouped[m.company_id][m.statement_type][m.financial_year_id].get(m.metric_name)
        if cur is None or _priority_rank(m.verification_status) < _priority_rank(
            cur.verification_status
        ):
            grouped[m.company_id][m.statement_type][m.financial_year_id][m.metric_name] = m

    inputs: list[CompanyScreeningInput] = []
    computed_map: dict[int, ComputedCompanyMetrics] = {}
    pref_stmt = cfg.preferred_statement_type
    alt_stmt = "standalone" if pref_stmt == "consolidated" else "consolidated"

    for comp in companies:
        stmt_map = grouped.get(comp.id, {})
        chosen_stmt = (
            pref_stmt
            if stmt_map.get(pref_stmt)
            else (alt_stmt if stmt_map.get(alt_stmt) else pref_stmt)
        )
        fy_dict = stmt_map.get(chosen_stmt, {})

        yearly_inputs: list[YearlyFinancialInput] = []
        statuses_seen: set[str] = set()
        labels_seen: set[str] = set()

        for fy in fy_rows:
            m_map = fy_dict.get(fy.id)
            if not m_map:
                continue

            def _val(
                name: str,
                _m: dict[str, FinancialMetric] = m_map,
                _statuses: set[str] = statuses_seen,
                _labels: set[str] = labels_seen,
            ) -> float | None:
                rec = _m.get(name)
                if rec is None:
                    return None
                _statuses.add(rec.verification_status)
                if rec.data_label:
                    _labels.add(rec.data_label)
                return rec.metric_value

            yearly_inputs.append(
                YearlyFinancialInput(
                    fy_label=fy_by_id[fy.id].fy_label,
                    revenue=_val("revenue"),
                    net_profit=_val("net_profit"),
                    ebit=_val("ebit"),
                    total_debt=_val("total_debt"),
                    shareholders_equity=_val("shareholders_equity"),
                    capital_employed=_val("capital_employed"),
                    total_assets=_val("total_assets"),
                    current_liabilities=_val("current_liabilities"),
                    eps=_val("eps"),
                    reported_roe=_val("reported_roe"),
                    reported_roce=_val("reported_roce"),
                    reported_debt_to_equity=_val("reported_debt_to_equity"),
                    reported_pe=_val("reported_pe"),
                )
            )

        md = latest_market.get(comp.id)
        mcap_cr = md.market_cap_cr if md else None
        price = md.market_price if md else None
        pe_rep = md.pe_reported if md else None
        if md is not None:
            statuses_seen.add(md.verification_status)
            if md.data_label:
                labels_seen.add(md.data_label)

        computed = compute_company_five_year_metrics(
            yearly_inputs,
            market_price=price,
            market_cap_cr=mcap_cr,
            reported_pe=pe_rep,
            config=cfg,
        )
        computed_map[comp.id] = computed

        # Determine dominant provenance status (never hide demo data)
        if (
            "demo" in statuses_seen
            and "verified" not in statuses_seen
            and "calculated" not in statuses_seen
            and "unverified" not in statuses_seen
            and "user_imported" not in statuses_seen
        ):
            ver_status = "demo"
            data_label = DEMO_DATA_LABEL
        elif "verified" in statuses_seen or "calculated" in statuses_seen:
            ver_status = "verified"
            data_label = "; ".join(sorted(labels_seen))
        elif "unverified" in statuses_seen or "user_imported" in statuses_seen:
            ver_status = "unverified"
            data_label = "; ".join(sorted(labels_seen))
        else:
            ver_status = "unavailable"
            data_label = ""

        if verified_only and ver_status != "verified":
            continue

        inputs.append(
            CompanyScreeningInput(
                company_id=comp.id,
                nse_symbol=comp.nse_symbol,
                company_name=comp.company_name,
                sector=comp.sector,
                industry=comp.industry,
                market_cap_category=comp.market_cap_category,
                market_cap_cr=mcap_cr,
                market_price=price,
                roe=computed.latest_roe,
                roce=computed.latest_roce,
                debt_to_equity=computed.latest_debt_to_equity,
                pe=computed.latest_pe,
                sales_cagr_3y=computed.sales_cagr_3y,
                sales_cagr_5y=computed.sales_cagr_5y,
                profit_cagr_3y=computed.profit_cagr_3y,
                profit_cagr_5y=computed.profit_cagr_5y,
                roe_history=computed.roe_history,
                roce_history=computed.roce_history,
                verification_status=ver_status,
                data_label=data_label,
                statement_type=chosen_stmt,
                latest_fy=computed.latest_fy,
            )
        )

    return inputs, computed_map


def execute_and_optionally_persist_screening(
    session: Session,
    strategy: ScreeningStrategySpec,
    *,
    strategy_id: int | None = None,
    persist_run: bool = False,
    verified_only: bool = False,
) -> ScreeningBatchResult:
    """Run screening against database companies and optionally record results."""
    inputs, _ = load_company_screening_inputs(
        session, formula_config=strategy.formula_config, verified_only=verified_only
    )
    batch = run_screening(inputs, strategy)

    if persist_run and batch.outcomes:
        run_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        for out in batch.outcomes:
            c = out.company
            session.add(
                ScreeningResult(
                    run_id=run_id,
                    strategy_id=strategy_id,
                    strategy_name=strategy.name,
                    company_id=c.company_id,
                    passed=out.passed,
                    status=out.status,
                    matched_conditions=out.matched_reasons,
                    failed_conditions=out.failed_reasons,
                    missing_conditions=out.missing_reasons,
                    snapshot_metrics={
                        "roe": c.roe,
                        "roce": c.roce,
                        "debt_to_equity": c.debt_to_equity,
                        "pe": c.pe,
                        "sales_cagr_5y": c.sales_cagr_5y,
                        "profit_cagr_5y": c.profit_cagr_5y,
                        "market_cap_cr": c.market_cap_cr,
                    },
                    run_timestamp=now,
                )
            )
        session.commit()

    return batch


def list_strategies(session: Session) -> list[ScreeningStrategy]:
    """Return all active saved screening strategies."""
    return list(
        session.scalars(
            select(ScreeningStrategy)
            .options(joinedload(ScreeningStrategy.conditions))
            .where(ScreeningStrategy.is_active.is_(True))
            .order_by(ScreeningStrategy.is_default.desc(), ScreeningStrategy.updated_at.desc())
        )
        .unique()
        .all()
    )


def strategy_model_to_spec(model: ScreeningStrategy) -> ScreeningStrategySpec:
    """Convert ORM ScreeningStrategy to core ScreeningStrategySpec."""
    meta = model.metadata_filters or {}
    cfg = FormulaConfig(**(model.formula_config or {}))
    conditions = [
        ScreeningConditionSpec(
            metric_key=c.metric_key,  # type: ignore[arg-type]
            operator=c.operator,  # type: ignore[arg-type]
            threshold_min=c.threshold_min,
            threshold_max=c.threshold_max,
            lookback_years=c.lookback_years,
            missing_policy=c.missing_policy,  # type: ignore[arg-type]
        )
        for c in model.conditions
    ]
    return ScreeningStrategySpec(
        name=model.name,
        description=model.description,
        logical_operator=model.logical_operator,  # type: ignore[arg-type]
        conditions=conditions,
        sectors=meta.get("sectors", []),
        industries=meta.get("industries", []),
        market_cap_categories=meta.get("market_cap_categories", []),
        search_query=meta.get("search_query", ""),
        formula_config=cfg,
    )


def save_strategy(
    session: Session,
    spec: ScreeningStrategySpec,
) -> ScreeningStrategy:
    """Create or update a saved screening strategy with its conditions."""
    existing = session.scalar(
        select(ScreeningStrategy)
        .options(joinedload(ScreeningStrategy.conditions))
        .where(ScreeningStrategy.name == spec.name)
    )
    meta = {
        "sectors": spec.sectors,
        "industries": spec.industries,
        "market_cap_categories": spec.market_cap_categories,
        "search_query": spec.search_query,
    }
    if existing is None:
        strategy = ScreeningStrategy(
            name=spec.name,
            description=spec.description,
            logical_operator=spec.logical_operator,
            formula_config=spec.formula_config.model_dump(),
            metadata_filters=meta,
            is_default=False,
            is_active=True,
        )
        session.add(strategy)
        session.flush()
    else:
        strategy = existing
        strategy.description = spec.description
        strategy.logical_operator = spec.logical_operator
        strategy.formula_config = spec.formula_config.model_dump()
        strategy.metadata_filters = meta
        strategy.is_active = True
        strategy.conditions.clear()
        session.flush()

    for idx, cond in enumerate(spec.conditions):
        strategy.conditions.append(
            ScreeningCondition(
                strategy_id=strategy.id,
                metric_key=cond.metric_key,
                operator=cond.operator,
                threshold_min=cond.threshold_min,
                threshold_max=cond.threshold_max,
                lookback_years=cond.lookback_years,
                missing_policy=cond.missing_policy,
                order_index=idx,
            )
        )

    session.add(
        AuditLog(
            action="SAVE_STRATEGY",
            entity_type="screening_strategy",
            entity_id=str(strategy.id),
            details={"name": spec.name, "conditions_count": len(spec.conditions)},
        )
    )
    session.commit()
    session.refresh(strategy)
    return strategy


def rename_strategy(
    session: Session, strategy_id: int, new_name: str, description: str | None = None
) -> ScreeningStrategy:
    """Rename an existing saved strategy."""
    strategy = session.get(ScreeningStrategy, strategy_id)
    if strategy is None:
        raise ValueError(f"Strategy ID {strategy_id} not found.")
    old_name = strategy.name
    strategy.name = new_name.strip()
    if description is not None:
        strategy.description = description
    session.add(
        AuditLog(
            action="RENAME_STRATEGY",
            entity_type="screening_strategy",
            entity_id=str(strategy_id),
            details={"old_name": old_name, "new_name": strategy.name},
        )
    )
    session.commit()
    session.refresh(strategy)
    return strategy


def delete_strategy(session: Session, strategy_id: int) -> bool:
    """Delete a saved strategy (protects deleting the built-in default if desired, or removes cleanly)."""
    strategy = session.get(ScreeningStrategy, strategy_id)
    if strategy is None:
        return False
    name = strategy.name
    session.delete(strategy)
    session.add(
        AuditLog(
            action="DELETE_STRATEGY",
            entity_type="screening_strategy",
            entity_id=str(strategy_id),
            details={"name": name},
        )
    )
    session.commit()
    return True


def get_company_detail(
    session: Session,
    symbol_or_id: str | int,
    *,
    strategy: ScreeningStrategySpec | None = None,
    formula_config: FormulaConfig | None = None,
) -> dict[str, Any] | None:
    """Return full company overview, 5Y table (latest-first), charts data, and Mentor Notes."""
    if isinstance(symbol_or_id, int) or str(symbol_or_id).isdigit():
        comp = session.get(Company, int(symbol_or_id))
    else:
        sym = str(symbol_or_id).strip().upper()
        comp = session.scalar(select(Company).where(Company.nse_symbol == sym))
        if comp is None:
            # Handle symbol history lookup
            for candidate in session.scalars(select(Company)).all():
                if sym in (candidate.previous_symbols or []):
                    comp = candidate
                    break
    if comp is None:
        return None

    active_strategy = strategy or default_screening_strategy()
    cfg = formula_config or active_strategy.formula_config
    inputs, computed_map = load_company_screening_inputs(session, formula_config=cfg)

    comp_input = next((c for c in inputs if c.company_id == comp.id), None)
    computed = computed_map.get(comp.id)
    if comp_input is None or computed is None:
        return None

    outcome: CompanyScreeningOutcome = evaluate_company(comp_input, active_strategy)
    mentor_notes = generate_mentor_notes(
        company_name=comp.company_name,
        nse_symbol=comp.nse_symbol,
        screening_outcome=outcome,
        metrics=computed,
        verification_status=comp_input.verification_status,
        data_label=comp_input.data_label,
    )

    # Latest 5 available years displayed latest-first
    five_year_latest_first = list(reversed(computed.yearly_records[-5:]))

    md_candidates = session.scalars(
        select(MarketData).where(MarketData.company_id == comp.id)
    ).all()
    latest_md = (
        sorted(
            md_candidates,
            key=lambda m: (_priority_rank(m.verification_status), -m.as_of_date.toordinal(), -m.id),
        )[0]
        if md_candidates
        else None
    )
    latest_metric_dt = session.scalar(
        select(func.max(FinancialMetric.retrieval_date)).where(
            FinancialMetric.company_id == comp.id
        )
    )

    provenance_rows = session.execute(
        select(
            FinancialYear.fy_label,
            FinancialMetric.statement_type,
            FinancialMetric.metric_name,
            FinancialMetric.metric_value,
            FinancialMetric.unit,
            FinancialMetric.is_reported,
            FinancialMetric.verification_status,
            FinancialMetric.data_label,
            FinancialMetric.source_document,
            FinancialMetric.reporting_date,
            FinancialMetric.retrieval_date,
        )
        .join(FinancialYear, FinancialYear.id == FinancialMetric.financial_year_id)
        .where(FinancialMetric.company_id == comp.id)
        .order_by(FinancialYear.fy_end_year.desc(), FinancialMetric.metric_name)
    ).all()

    hist_rows = session.scalars(
        select(HistoricalPrice)
        .where(HistoricalPrice.company_id == comp.id)
        .order_by(HistoricalPrice.trade_date.desc())
        .limit(90)
    ).all()

    quarterly_rows = session.execute(
        select(
            FinancialMetric.period_label,
            FinancialMetric.statement_type,
            FinancialMetric.metric_name,
            FinancialMetric.metric_value,
            FinancialMetric.unit,
            FinancialMetric.verification_status,
            FinancialMetric.source_document,
        )
        .where(
            FinancialMetric.company_id == comp.id,
            FinancialMetric.statement_period == "quarterly",
        )
        .order_by(FinancialMetric.period_label.desc(), FinancialMetric.metric_name)
    ).all()

    return {
        "company": {
            "id": comp.id,
            "nse_symbol": comp.nse_symbol,
            "previous_symbols": comp.previous_symbols,
            "isin": comp.isin,
            "series": comp.series,
            "listing_date": comp.listing_date,
            "company_name": comp.company_name,
            "sector": comp.sector,
            "industry": comp.industry,
            "market_cap_category": comp.market_cap_category,
            "market_cap_cr": comp_input.market_cap_cr,
            "market_price": comp_input.market_price,
            "previous_close": latest_md.previous_close if latest_md else None,
            "open_price": latest_md.open_price if latest_md else None,
            "high_price": latest_md.high_price if latest_md else None,
            "low_price": latest_md.low_price if latest_md else None,
            "volume": latest_md.volume if latest_md else None,
            "pct_change": latest_md.pct_change if latest_md else None,
            "fifty_two_week_high": latest_md.fifty_two_week_high if latest_md else None,
            "fifty_two_week_low": latest_md.fifty_two_week_low if latest_md else None,
            "price_status": latest_md.price_status if latest_md else "Unavailable",
            "delay_note": latest_md.delay_note if latest_md else "",
            "market_timestamp": latest_md.market_timestamp if latest_md else None,
            "statement_type": comp_input.statement_type,
            "verification_status": comp_input.verification_status,
            "data_label": comp_input.data_label,
            "last_updated": (latest_metric_dt or comp.updated_at),
            "price_as_of": latest_md.as_of_date if latest_md else None,
        },
        "computed": computed,
        "five_year_latest_first": five_year_latest_first,
        "chronological_records": computed.yearly_records[-5:],
        "historical_prices": [
            {
                "Date": h.trade_date,
                "Open": h.open_price,
                "High": h.high_price,
                "Low": h.low_price,
                "Close": h.close_price,
                "Prev Close": h.prev_close,
                "Volume": h.volume,
                "Status": h.price_status,
            }
            for h in hist_rows
        ],
        "quarterly_records": [dict(q._mapping) for q in quarterly_rows],
        "screening_outcome": outcome,
        "mentor_notes": mentor_notes,
        "provenance_records": [dict(r._mapping) for r in provenance_rows],
    }


def get_dashboard_summary(
    session: Session,
    *,
    strategy: ScreeningStrategySpec | None = None,
    verified_only: bool = False,
) -> dict[str, Any]:
    """Compute live database-driven KPIs and chart datasets for Module 1."""
    active_strategy = strategy
    if active_strategy is None:
        db_strategies = list_strategies(session)
        active_strategy = (
            strategy_model_to_spec(db_strategies[0])
            if db_strategies
            else default_screening_strategy()
        )
    else:
        db_strategies = list_strategies(session)

    total_companies = session.scalar(select(func.count(Company.id))) or 0
    last_metric_update = session.scalar(select(func.max(FinancialMetric.retrieval_date)))
    last_import = session.scalar(
        select(ImportedFile).order_by(desc(ImportedFile.created_at)).limit(1)
    )

    batch = execute_and_optionally_persist_screening(
        session, active_strategy, persist_run=False, verified_only=verified_only
    )
    passing_outcomes = [o for o in batch.outcomes if o.passed]
    passing_sorted = sorted(
        passing_outcomes,
        key=lambda o: (o.company.roe or -999.0, o.company.sales_cagr_5y or -999.0),
        reverse=True,
    )

    sector_counts: dict[str, int] = defaultdict(int)
    sector_pass_counts: dict[str, int] = defaultdict(int)
    mcap_counts: dict[str, int] = defaultdict(int)
    for o in batch.outcomes:
        sector_counts[o.company.sector] += 1
        mcap_counts[o.company.market_cap_category] += 1
        if o.passed:
            sector_pass_counts[o.company.sector] += 1

    recent_runs = session.execute(
        select(
            ScreeningResult.run_id,
            ScreeningResult.strategy_name,
            ScreeningResult.run_timestamp,
            func.count(ScreeningResult.id).label("screened"),
        )
        .group_by(
            ScreeningResult.run_id, ScreeningResult.strategy_name, ScreeningResult.run_timestamp
        )
        .order_by(desc(ScreeningResult.run_timestamp))
        .limit(5)
    ).all()

    recent_imports = session.scalars(
        select(ImportedFile).order_by(desc(ImportedFile.created_at)).limit(5)
    ).all()
    quality_alerts_count = (
        session.scalar(
            select(func.count(DataQualityLog.id)).where(DataQualityLog.resolved.is_(False))
        )
        or 0
    )

    return {
        "kpis": {
            "total_companies": total_companies,
            "total_screened": batch.total_evaluated,
            "passing_count": batch.passed_count,
            "failing_count": batch.failed_count + batch.insufficient_data_count,
            "active_strategies": len(db_strategies),
            "last_update": last_metric_update,
            "last_import_name": last_import.filename if last_import else "Demo Seed Dataset",
            "elapsed_ms": batch.elapsed_ms,
            "open_quality_alerts": quality_alerts_count,
        },
        "active_strategy_name": active_strategy.name,
        "top_20_passing": passing_sorted[:20],
        "all_outcomes": batch.outcomes,
        "sector_distribution": [
            {"Sector": sec, "Total": cnt, "Passing": sector_pass_counts[sec]}
            for sec, cnt in sorted(sector_counts.items())
        ],
        "mcap_distribution": [
            {"Category": cat, "Count": cnt} for cat, cnt in sorted(mcap_counts.items())
        ],
        "recent_runs": [dict(r._mapping) for r in recent_runs],
        "recent_imports": [
            {
                "filename": imp.filename,
                "format": imp.file_format,
                "rows": imp.row_count,
                "status": imp.status,
                "created_at": imp.created_at,
            }
            for imp in recent_imports
        ],
    }
