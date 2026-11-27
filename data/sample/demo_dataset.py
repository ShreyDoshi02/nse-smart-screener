"""Deterministic 120-company 6-year NSE sample dataset generator and DB seeder.

IMPORTANT:
All generated records are strictly synthetic demonstration data and are explicitly
labelled: "DEMO DATA — NOT VERIFIED REAL MARKET DATA."
"""

from __future__ import annotations

import random
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.config import DEMO_DATA_LABEL
from core.screening_engine import default_screening_strategy
from database.models import (
    AuditLog,
    Company,
    DataSource,
    FinancialMetric,
    FinancialYear,
    MarketData,
    ScreeningCondition,
    ScreeningStrategy,
)

DEMO_SOURCE_NAME = "NSE Smart Screener Demo Generator"

SECTOR_TEMPLATES: dict[str, list[tuple[str, str, str]]] = {
    "Banking": [
        ("HDFCBANK", "HDFC Bank Sample Ltd", "Private Sector Bank"),
        ("ICICIBANK", "ICICI Bank Sample Ltd", "Private Sector Bank"),
        ("SBIN", "State Bank Sample Corp", "Public Sector Bank"),
        ("AXISBANK", "Axis Bank Sample Ltd", "Private Sector Bank"),
        ("KOTAKBANK", "Kotak Mahindra Sample Bank", "Private Sector Bank"),
        ("INDUSINDBK", "IndusInd Sample Bank", "Private Sector Bank"),
        ("BANKBARODA", "Bank of Baroda Sample", "Public Sector Bank"),
        ("FEDERALBNK", "Federal Bank Sample Ltd", "Regional Private Bank"),
        ("IDFCFIRSTB", "IDFC First Sample Bank", "Private Sector Bank"),
        ("KARURVYSYA", "Karur Vysya Sample Bank", "Regional Private Bank"),
        ("CUB", "City Union Sample Bank", "Regional Private Bank"),
        ("DCBBANK", "DCB Sample Bank Ltd", "Regional Private Bank"),
    ],
    "IT": [
        ("TCS", "Tata Consultancy Sample Ltd", "IT Services & Consulting"),
        ("INFY", "Infosys Sample Ltd", "IT Services & Consulting"),
        ("WIPRO", "Wipro Sample Ltd", "IT Services & Consulting"),
        ("HCLTECH", "HCL Technologies Sample Ltd", "IT Services & Consulting"),
        ("TECHM", "Tech Mahindra Sample Ltd", "IT Services & Consulting"),
        ("LTIM", "LTIMindtree Sample Ltd", "IT Services & Consulting"),
        ("PERSISTENT", "Persistent Systems Sample", "Engineering R&D"),
        ("COFORGE", "Coforge Sample Ltd", "Digital Solutions"),
        ("MPHASIS", "Mphasis Sample Ltd", "Cloud & Cognitive"),
        ("KPITTECH", "KPIT Technologies Sample", "Automotive Software"),
        ("TATAELXSI", "Tata Elxsi Sample Ltd", "Embedded Design"),
        ("CYIENT", "Cyient Sample Ltd", "Engineering Services"),
    ],
    "Pharma": [
        ("SUNPHARMA", "Sun Pharma Sample Ind", "Specialty Pharmaceuticals"),
        ("CIPLA", "Cipla Sample Ltd", "Formulations"),
        ("DRREDDY", "Dr. Reddy's Sample Labs", "Generics & APIs"),
        ("DIVISLAB", "Divi's Sample Laboratories", "APIs & Custom Synthesis"),
        ("LUPIN", "Lupin Sample Ltd", "Formulations"),
        ("AUROPHARMA", "Aurobindo Pharma Sample", "Generics & Injectables"),
        ("TORNTPHARM", "Torrent Pharma Sample", "Branded Formulations"),
        ("ALKEM", "Alkem Laboratories Sample", "Domestic Formulations"),
        ("IPCALAB", "IPCA Laboratories Sample", "APIs & Formulations"),
        ("LAURUSLABS", "Laurus Labs Sample Ltd", "APIs & CDMO"),
        ("JBCHEPHARM", "JB Chemicals & Pharma Sample", "Branded Generics"),
        ("AJANTPHARM", "Ajanta Pharma Sample Ltd", "Specialty Formulations"),
    ],
    "Chemicals": [
        ("PIDILITIND", "Pidilite Industries Sample", "Specialty Adhesives"),
        ("SRF", "SRF Sample Ltd", "Fluorochemicals"),
        ("NAVINFLUOR", "Navin Fluorine Sample", "Fluorochemicals"),
        ("DEEPAKNTR", "Deepak Nitrite Sample", "Basic & Fine Chemicals"),
        ("AARTIIND", "Aarti Industries Sample", "Specialty Chemicals"),
        ("ATUL", "Atul Sample Ltd", "Diversified Chemicals"),
        ("TATACHEM", "Tata Chemicals Sample", "Soda Ash & Specialty"),
        ("VINATIORGA", "Vinati Organics Sample", "Specialty Monomers"),
        ("ALKYLAMINE", "Alkyl Amines Sample", "Aliphatic Amines"),
        ("CLEAN", "Clean Science Sample Ltd", "Catalytic Chemicals"),
        ("GUJFLUORO", "Gujarat Fluorochemicals Sample", "Fluoropolymers"),
        ("FINEORG", "Fine Organic Sample Ind", "Oleochemical Additives"),
    ],
    "FMCG": [
        ("HINDUNILVR", "Hindustan Unilever Sample", "Personal & Home Care"),
        ("ITC", "ITC Sample Ltd", "Diversified FMCG"),
        ("NESTLEIND", "Nestle India Sample Ltd", "Packaged Foods"),
        ("BRITANNIA", "Britannia Industries Sample", "Bakery & Dairy"),
        ("DABUR", "Dabur India Sample Ltd", "Ayurvedic & Personal Care"),
        ("MARICO", "Marico Sample Ltd", "Edible Oils & Hair Care"),
        ("GODREJCP", "Godrej Consumer Sample", "Household & Personal Care"),
        ("TATACONSUM", "Tata Consumer Sample Ltd", "Beverages & Foods"),
        ("COLPAL", "Colgate-Palmolive Sample", "Oral Care"),
        ("VBL", "Varun Beverages Sample", "Carbonated Beverages"),
        ("EMAMILTD", "Emami Sample Ltd", "Personal Care"),
        ("RADICO", "Radico Khaitan Sample", "Alcobev"),
    ],
    "Automobile": [
        ("MARUTI", "Maruti Suzuki Sample Ltd", "Passenger Vehicles"),
        ("TATAMOTORS", "Tata Motors Sample Ltd", "Commercial & EV"),
        ("M&M", "Mahindra & Mahindra Sample", "SUVs & Tractors"),
        ("BAJAJ-AUTO", "Bajaj Auto Sample Ltd", "Two & Three Wheelers"),
        ("EICHERMOT", "Eicher Motors Sample Ltd", "Motorcycles & CVs"),
        ("HEROMOTOCO", "Hero MotoCorp Sample", "Two Wheelers"),
        ("TVSMOTOR", "TVS Motor Sample Ltd", "Two Wheelers"),
        ("BHARATFORG", "Bharat Forge Sample Ltd", "Auto Forgings"),
        ("MOTHERSON", "Samvardhana Motherson Sample", "Auto Components"),
        ("BALKRISIND", "Balkrishna Industries Sample", "Off-Highway Tyres"),
        ("APOLLOTYRE", "Apollo Tyres Sample Ltd", "Tyres & Tubes"),
        ("UNO-MINDA", "Uno Minda Sample Ltd", "Auto Electronics"),
    ],
    "Infrastructure": [
        ("LT", "Larsen & Toubro Sample", "EPC & Engineering"),
        ("ADANIPORTS", "Adani Ports Sample Ltd", "Port Infrastructure"),
        ("SIEMENS", "Siemens India Sample Ltd", "Industrial Automation"),
        ("ABB", "ABB India Sample Ltd", "Electrification & Robotics"),
        ("CGPOWER", "CG Power Sample Ltd", "Power Equipment"),
        ("CUMMINSIND", "Cummins India Sample Ltd", "Industrial Engines"),
        ("THERMAX", "Thermax Sample Ltd", "Energy & Environment"),
        ("KEC", "KEC International Sample", "Power Transmission EPC"),
        ("KALPATPOWER", "Kalpataru Projects Sample", "T&D Infrastructure"),
        ("PNCINFRA", "PNC Infratech Sample Ltd", "Highways & Bridges"),
        ("KNRCON", "KNR Constructions Sample", "Roads & Irrigation"),
        ("GRINFRA", "GR Infraprojects Sample", "Transport Infrastructure"),
    ],
    "Energy": [
        ("RELIANCE", "Reliance Industries Sample", "Oil, Gas & New Energy"),
        ("ONGC", "ONGC Sample Corp", "Upstream Oil & Gas"),
        ("NTPC", "NTPC Sample Ltd", "Thermal & Renewable Power"),
        ("POWERGRID", "Power Grid Sample Corp", "Power Transmission"),
        ("TATAPOWER", "Tata Power Sample Ltd", "Integrated Power"),
        ("BPCL", "BPCL Sample Corp", "Refining & Marketing"),
        ("IOC", "Indian Oil Sample Corp", "Refining & Marketing"),
        ("GAIL", "GAIL India Sample Ltd", "Gas Transmission"),
        ("IGL", "Indraprastha Gas Sample", "City Gas Distribution"),
        ("MGL", "Mahanagar Gas Sample Ltd", "City Gas Distribution"),
        ("PETRONET", "Petronet LNG Sample Ltd", "LNG Regasification"),
        ("NHPC", "NHPC Sample Ltd", "Hydropower Generation"),
    ],
    "Metals": [
        ("TATASTEEL", "Tata Steel Sample Ltd", "Integrated Steel"),
        ("JSWSTEEL", "JSW Steel Sample Ltd", "Integrated Steel"),
        ("HINDALCO", "Hindalco Industries Sample", "Aluminium & Copper"),
        ("VEDL", "Vedanta Sample Ltd", "Diversified Metals"),
        ("COALINDIA", "Coal India Sample Ltd", "Coal Mining"),
        ("NMDC", "NMDC Sample Ltd", "Iron Ore Mining"),
        ("SAIL", "SAIL Sample Ltd", "Steel Manufacturing"),
        ("JINDALSTEL", "Jindal Steel & Power Sample", "Steel & Power"),
        ("APLAPOLLO", "APL Apollo Tubes Sample", "Structural Steel Tubes"),
        ("RATNAMANI", "Ratnamani Metals Sample", "Stainless Steel Pipes"),
        ("WELCORP", "Welspun Corp Sample Ltd", "Line Pipes"),
        ("NATIONALUM", "NALCO Sample Ltd", "Aluminium & Alumina"),
    ],
    "Financial Services": [
        ("BAJFINANCE", "Bajaj Finance Sample Ltd", "Consumer NBFC"),
        ("BAJAJFINSV", "Bajaj Finserv Sample Ltd", "Financial Holding"),
        ("CHOLAFIN", "Cholamandalam Inv Sample", "Vehicle Finance"),
        ("SHRIRAMFIN", "Shriram Finance Sample", "CV & MSME Finance"),
        ("SBILIFE", "SBI Life Insurance Sample", "Life Insurance"),
        ("HDFCLIFE", "HDFC Life Insurance Sample", "Life Insurance"),
        ("ICICIGI", "ICICI Lombard Sample", "General Insurance"),
        ("MUTHOOTFIN", "Muthoot Finance Sample", "Gold Loan NBFC"),
        ("MANAPPURAM", "Manappuram Finance Sample", "Gold Loan NBFC"),
        ("CDSL", "CDSL Sample Ltd", "Capital Market Infrastructure"),
        ("BSE", "BSE Sample Exchange Ltd", "Stock Exchange"),
        ("CAMS", "CAMS Sample Services", "Mutual Fund Registrar"),
    ],
}

FISCAL_YEARS = [
    ("FY21", 2021, date(2020, 4, 1), date(2021, 3, 31)),
    ("FY22", 2022, date(2021, 4, 1), date(2022, 3, 31)),
    ("FY23", 2023, date(2022, 4, 1), date(2023, 3, 31)),
    ("FY24", 2024, date(2023, 4, 1), date(2024, 3, 31)),
    ("FY25", 2025, date(2024, 4, 1), date(2025, 3, 31)),
    ("FY26", 2026, date(2025, 4, 1), date(2026, 3, 31)),
]


def _market_cap_category(mcap_cr: float) -> str:
    if mcap_cr >= 20000.0:
        return "Large Cap"
    if mcap_cr >= 5000.0:
        return "Mid Cap"
    return "Small Cap"


def generate_demo_companies_payload(seed: int = 42) -> list[dict[str, Any]]:
    """Build 120 realistic synthetic Indian equity profiles with 6 years of history."""
    rng = random.Random(seed)
    payload: list[dict[str, Any]] = []

    for sector, entries in SECTOR_TEMPLATES.items():
        for idx, (symbol, name, industry) in enumerate(entries):
            # Mix quality profiles so screener produces realistic pass/fail distributions:
            # 0..4: High-quality compounders, 5..7: Moderate, 8..9: Leveraged/Low-ROE, 10: Loss/Turnaround, 11: Missing fields
            archetype = idx % 12
            is_bank_or_fin = sector in {"Banking", "Financial Services"} and industry not in {
                "Capital Market Infrastructure",
                "Stock Exchange",
                "Mutual Fund Registrar",
            }

            if archetype <= 4:
                base_rev = rng.uniform(1800, 35000)
                sales_g = rng.uniform(0.11, 0.21)
                net_margin = rng.uniform(0.12, 0.22)
                roe_target = rng.uniform(0.18, 0.28)
                de_target = 0.0 if archetype == 0 else rng.uniform(0.05, 0.38)
                pe_target = rng.uniform(14.0, 27.0)
            elif archetype <= 7:
                base_rev = rng.uniform(2500, 45000)
                sales_g = rng.uniform(0.06, 0.13)
                net_margin = rng.uniform(0.07, 0.13)
                roe_target = rng.uniform(0.11, 0.17)
                de_target = rng.uniform(0.35, 0.75)
                pe_target = rng.uniform(22.0, 42.0)
            elif archetype <= 9:
                base_rev = rng.uniform(1200, 20000)
                sales_g = rng.uniform(0.02, 0.09)
                net_margin = rng.uniform(0.04, 0.08)
                roe_target = rng.uniform(0.06, 0.12)
                de_target = rng.uniform(0.85, 1.85)
                pe_target = rng.uniform(28.0, 55.0)
            elif archetype == 10:
                # Loss-making / turnaround company -> tests negative earnings & PE unavailable
                base_rev = rng.uniform(800, 6000)
                sales_g = rng.uniform(-0.03, 0.07)
                net_margin = -0.04
                roe_target = -0.05
                de_target = rng.uniform(0.9, 1.6)
                pe_target = 0.0
            else:
                # Missing some metrics -> tests unavailable data handling
                base_rev = rng.uniform(1000, 9000)
                sales_g = rng.uniform(0.08, 0.15)
                net_margin = rng.uniform(0.10, 0.16)
                roe_target = rng.uniform(0.16, 0.22)
                de_target = rng.uniform(0.10, 0.40)
                pe_target = rng.uniform(16.0, 26.0)

            yearly_rows: list[dict[str, Any]] = []
            shares_cr = rng.uniform(12.0, 220.0)
            curr_rev = base_rev

            for y_idx, (fy_label, _, _, _) in enumerate(FISCAL_YEARS):
                if y_idx > 0:
                    jitter = rng.uniform(-0.025, 0.025)
                    curr_rev = max(100.0, curr_rev * (1.0 + sales_g + jitter))

                if archetype == 10 and y_idx >= 4:
                    profit = round(-abs(curr_rev * rng.uniform(0.02, 0.06)), 2)
                elif archetype == 10:
                    profit = round(curr_rev * rng.uniform(0.01, 0.03), 2)
                else:
                    margin_var = net_margin * rng.uniform(0.92, 1.08)
                    profit = round(curr_rev * margin_var, 2)

                # Derive realistic equity consistent with target ROE
                eff_roe = max(0.04, roe_target) if profit > 0 else 0.08
                equity = round(max(120.0, abs(profit) / eff_roe * rng.uniform(0.95, 1.05)), 2)

                if is_bank_or_fin:
                    # Banking/NBFC entities often lack conventional EBIT / Debt-Equity comparability
                    ebit: float | None = None
                    debt: float | None = (
                        None if archetype == 11 else round(equity * rng.uniform(2.5, 6.0), 2)
                    )
                elif archetype == 11 and y_idx == len(FISCAL_YEARS) - 1:
                    ebit = None
                    debt = None  # Explicitly missing, must not become 0
                else:
                    debt = (
                        round(equity * de_target * rng.uniform(0.92, 1.08), 2)
                        if de_target > 0
                        else 0.0
                    )
                    ebit = round((profit * 1.38) + (debt * 0.085), 2)

                eps = round(profit / shares_cr, 2)
                yearly_rows.append(
                    {
                        "fy_label": fy_label,
                        "revenue": round(curr_rev, 2),
                        "net_profit": profit,
                        "ebit": ebit,
                        "total_debt": debt,
                        "shareholders_equity": equity,
                        "eps": eps,
                    }
                )

            latest = yearly_rows[-1]
            if latest["eps"] > 0 and pe_target > 0:
                market_price = round(latest["eps"] * pe_target, 2)
                market_cap_cr = round(market_price * shares_cr, 2)
            else:
                market_price = round(rng.uniform(45.0, 220.0), 2)
                market_cap_cr = round(market_price * shares_cr, 2)

            payload.append(
                {
                    "nse_symbol": symbol,
                    "company_name": name,
                    "sector": sector,
                    "industry": industry,
                    "market_cap_cr": market_cap_cr,
                    "market_price": market_price,
                    "market_cap_category": _market_cap_category(market_cap_cr),
                    "yearly_rows": yearly_rows,
                }
            )

    return payload


def seed_demo_database(session: Session, *, seed: int = 42) -> dict[str, int]:
    """Populate database with demo source, fiscal years, 120 sample companies, and default strategy.

    Idempotent: skips seeding companies if demo companies already exist.
    """
    existing_count = session.scalar(select(Company.id).limit(1))
    if existing_count is not None:
        return {"companies_created": 0, "metrics_created": 0}

    now = datetime.now(UTC)
    demo_source = DataSource(
        name=DEMO_SOURCE_NAME,
        source_type="demo",
        base_url=None,
        is_verified=False,
        description=f"{DEMO_DATA_LABEL} Synthetic 120-company NSE sample dataset.",
    )
    session.add(demo_source)
    session.flush()

    fy_map: dict[str, FinancialYear] = {}
    for fy_label, end_yr, s_date, e_date in FISCAL_YEARS:
        fy = FinancialYear(
            fy_label=fy_label,
            fy_end_year=end_yr,
            start_date=s_date,
            end_date=e_date,
        )
        session.add(fy)
        fy_map[fy_label] = fy
    session.flush()

    companies_payload = generate_demo_companies_payload(seed=seed)
    metrics_created = 0

    for item in companies_payload:
        company = Company(
            nse_symbol=item["nse_symbol"],
            previous_symbols=[],
            company_name=item["company_name"],
            sector=item["sector"],
            industry=item["industry"],
            market_cap_category=item["market_cap_category"],
            reporting_currency="INR",
            is_active=True,
        )
        session.add(company)
        session.flush()

        session.add(
            MarketData(
                company_id=company.id,
                source_id=demo_source.id,
                as_of_date=date(2026, 3, 31),
                market_cap_cr=item["market_cap_cr"],
                market_price=item["market_price"],
                pe_reported=None,
                verification_status="demo",
                data_label=DEMO_DATA_LABEL,
                retrieval_date=now,
            )
        )

        for yrow in item["yearly_rows"]:
            fy = fy_map[yrow["fy_label"]]
            metric_pairs = [
                ("revenue", yrow["revenue"], "INR_CR"),
                ("net_profit", yrow["net_profit"], "INR_CR"),
                ("ebit", yrow["ebit"], "INR_CR"),
                ("total_debt", yrow["total_debt"], "INR_CR"),
                ("shareholders_equity", yrow["shareholders_equity"], "INR_CR"),
                ("eps", yrow["eps"], "INR"),
            ]
            for metric_name, val, unit in metric_pairs:
                status = "demo" if val is not None else "unavailable"
                session.add(
                    FinancialMetric(
                        company_id=company.id,
                        financial_year_id=fy.id,
                        source_id=demo_source.id,
                        statement_type="consolidated",
                        metric_name=metric_name,
                        metric_value=val,
                        unit=unit,
                        is_reported=True,
                        verification_status=status,
                        data_label=DEMO_DATA_LABEL,
                        source_document="Synthetic Seed Dataset",
                        reporting_date=fy.end_date,
                        retrieval_date=now,
                    )
                )
                metrics_created += 1

    # Seed default screening strategy
    default_spec = default_screening_strategy()
    strategy = ScreeningStrategy(
        name=default_spec.name,
        description=default_spec.description,
        logical_operator=default_spec.logical_operator,
        formula_config=default_spec.formula_config.model_dump(),
        metadata_filters={},
        is_default=True,
        is_active=True,
    )
    session.add(strategy)
    session.flush()

    for idx, cond in enumerate(default_spec.conditions):
        session.add(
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
            action="SEED_DEMO_DATASET",
            entity_type="database",
            entity_id="initial",
            details={
                "companies": len(companies_payload),
                "metrics": metrics_created,
                "label": DEMO_DATA_LABEL,
            },
        )
    )
    session.commit()
    return {"companies_created": len(companies_payload), "metrics_created": metrics_created}
