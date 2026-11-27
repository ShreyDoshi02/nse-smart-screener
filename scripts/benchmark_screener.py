"""Benchmark screening engine throughput across 2,000 companies (requirement: < 2.0s)."""

from __future__ import annotations

import random

from core.screening_engine import (
    CompanyScreeningInput,
    default_screening_strategy,
    run_screening,
)


def build_synthetic_2000(seed: int = 123) -> list[CompanyScreeningInput]:
    rng = random.Random(seed)
    sectors = ["IT", "Pharma", "Chemicals", "Banking", "FMCG", "Automobile", "Energy"]
    cats = ["Large Cap", "Mid Cap", "Small Cap"]
    items: list[CompanyScreeningInput] = []
    for i in range(2000):
        roe = round(rng.uniform(5.0, 32.0), 2)
        roce = round(rng.uniform(6.0, 35.0), 2)
        items.append(
            CompanyScreeningInput(
                company_id=i + 1,
                nse_symbol=f"SYM{i:04d}",
                company_name=f"Benchmark Company {i:04d} Ltd",
                sector=sectors[i % len(sectors)],
                industry="Benchmark Industry",
                market_cap_category=cats[i % len(cats)],
                market_cap_cr=round(rng.uniform(500.0, 150000.0), 2),
                market_price=round(rng.uniform(80.0, 4500.0), 2),
                roe=roe,
                roce=roce,
                debt_to_equity=round(rng.uniform(0.0, 1.5), 2),
                pe=round(rng.uniform(8.0, 48.0), 2),
                sales_cagr_3y=round(rng.uniform(2.0, 26.0), 2),
                sales_cagr_5y=round(rng.uniform(3.0, 24.0), 2),
                profit_cagr_3y=round(rng.uniform(1.0, 30.0), 2),
                profit_cagr_5y=round(rng.uniform(2.0, 28.0), 2),
                roe_history=[roe - 1.0, roe - 0.5, roe, roe + 0.2, roe],
                roce_history=[roce - 1.0, roce, roce, roce + 0.4, roce],
            )
        )
    return items


def main() -> None:
    companies = build_synthetic_2000()
    strategy = default_screening_strategy()
    result = run_screening(companies, strategy)
    print(
        f"Evaluated {result.total_evaluated} companies in {result.elapsed_ms:.2f} ms "
        f"(Pass: {result.passed_count}, Fail: {result.failed_count}, "
        f"Insufficient: {result.insufficient_data_count})"
    )
    assert result.elapsed_ms < 2000.0, f"Exceeded 2,000 ms budget: {result.elapsed_ms:.2f} ms"


if __name__ == "__main__":
    main()
