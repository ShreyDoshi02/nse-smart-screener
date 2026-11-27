"""Pydantic v2 request and response schemas for FastAPI endpoints."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from core.config import FormulaConfig
from core.screening_engine import ScreeningConditionSpec, ScreeningStrategySpec


class RunScreenRequest(BaseModel):
    strategy: ScreeningStrategySpec
    persist_run: bool = False
    strategy_id: int | None = None


class StrategyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    logical_operator: str = "AND"
    conditions: list[ScreeningConditionSpec] = Field(default_factory=list)
    metadata_filters: dict[str, Any] = Field(default_factory=dict)
    formula_config: FormulaConfig = Field(default_factory=FormulaConfig)


class StrategyRenameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None


class AssistantAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    nse_symbol: str | None = None
    strategy_id: int | None = None
