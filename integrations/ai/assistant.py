"""Smart Financial Assistant: educational Q&A over verified application data.

Safety & compliance rules:
1. Never invent financial figures.
2. Never calculate ratios or screening pass/fail independently.
3. Clearly distinguish facts (from verified app context) from general educational concepts.
4. Explicitly state unavailable data.
5. Never generate buy/sell recommendations, price targets, or return guarantees.
6. Application must work 100% offline with zero AI API key via deterministic fallback.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import httpx

from core.config import AppSettings, get_settings

EDUCATIONAL_DISCLAIMER = (
    "Educational explanation only — not investment advice, a buy/sell recommendation, "
    "or a price target. All figures shown come strictly from the application's database."
)

SYSTEM_PROMPT = """You are the Smart Financial Assistant inside NSE Smart Screener.
Rules you MUST follow strictly:
1. Only cite financial numbers explicitly present in the provided JSON context. Never invent or estimate missing figures.
2. If a figure is null/missing, explicitly state that it is unavailable in the current dataset.
3. Never recalculate screening pass/fail status on your own; rely on mentor_notes in the context.
4. Clearly separate factual numbers from educational interpretation.
5. Never issue buy, sell, hold recommendations, price targets, or return guarantees.
6. End with a brief educational disclaimer.
"""


@dataclass(frozen=True)
class AssistantResponse:
    """Structured reply returned to the UI and API."""

    answer: str
    mode: str  # "deterministic_fallback" | "openai" | "gemini"
    disclaimer: str = EDUCATIONAL_DISCLAIMER


def _deterministic_answer(question: str, context: dict[str, Any]) -> str:
    """Provide accurate, rule-based educational answers without any LLM API key."""
    q = question.strip().lower()
    has_ctx = bool(context.get("has_company_context"))

    concept_sections: list[str] = []

    if "roe" in q:
        concept_sections.append(
            "**What ROE (Return on Equity) means:**\n"
            "ROE measures how efficiently a company generates net profit from shareholders' equity:\n"
            "`ROE = (Net Profit / Average Shareholders' Equity) × 100`.\n"
            "Higher, consistent ROE generally indicates stronger capital efficiency, though it must be "
            "evaluated alongside leverage (Debt/Equity) because high debt can artificially inflate ROE."
        )
    if "roce" in q:
        concept_sections.append(
            "**What ROCE (Return on Capital Employed) indicates:**\n"
            "ROCE measures operating profitability before interest and taxes relative to total capital "
            "deployed (equity + debt): `ROCE = (EBIT / Capital Employed) × 100`.\n"
            "Unlike ROE, ROCE accounts for debt financing and helps compare capital-intensive businesses."
        )
    if "debt" in q or "d/e" in q or "leverage" in q:
        concept_sections.append(
            "**Why Debt/Equity is important:**\n"
            "`Debt/Equity = Total Debt / Shareholders' Equity`. It indicates financial leverage and "
            "balance-sheet resilience. Lower leverage reduces interest burden and distress risk during "
            "industry downturns. A `0.00` value indicates zero reported debt, whereas `N/A` means data is unavailable."
        )
    if "pe" in q and "pb" in q:
        concept_sections.append(
            "**Difference between PE and PB:**\n"
            "- **PE (Price-to-Earnings):** `Market Price / EPS`. Shows how many rupees the market pays "
            "per rupee of earnings. It is unavailable when earnings are zero or negative.\n"
            "- **PB (Price-to-Book):** `Market Price / Book Value per Share`. Compares market valuation "
            "to accounting net worth, commonly used for banks, NBFCs, and asset-heavy businesses."
        )
    elif "pe" in q and "pe" in q.split():
        concept_sections.append(
            "**What PE Ratio indicates:**\n"
            "`PE = Market Price / EPS`. It reflects the valuation multiple investors pay for current earnings. "
            "When a company reports negative or zero earnings, PE is treated as unavailable."
        )

    company_sections: list[str] = []
    if has_ctx:
        name = context.get("company_name", "Selected Company")
        sym = context.get("nse_symbol", "")
        ver_status = str(context.get("verification_status", "demo")).upper()
        data_label = context.get("data_label", "")
        provenance_note = (
            f"*(Source status: {ver_status}" + (f" — {data_label}" if data_label else "") + ")*"
        )

        if any(k in q for k in ("pass", "fail", "screen", "why", "reason")):
            notes = context.get("mentor_notes") or {}
            headline = notes.get("headline", f"Screening evaluation for {name} ({sym}):")
            lines = [f"**{headline}** {provenance_note}"]
            for r in notes.get("passed_reasons", []):
                lines.append(f"- Passed: {r}")
            for r in notes.get("failed_reasons", []):
                lines.append(f"- Failed: {r}")
            for r in notes.get("missing_reasons", []):
                lines.append(f"- Missing/Unavailable: {r}")
            company_sections.append("\n".join(lines))

        if any(
            k in q
            for k in ("sales", "growth", "5 year", "five year", "trend", "explain", "summary")
        ):
            yearly = context.get("yearly_records") or []
            s3 = context.get("sales_cagr_3y")
            s5 = context.get("sales_cagr_5y")
            p3 = context.get("profit_cagr_3y")
            p5 = context.get("profit_cagr_5y")
            lines = [f"**Verified Financial Trends for {name} ({sym})** {provenance_note}"]
            lines.append(
                f"- **Sales CAGR:** 3Y = {f'{s3:.2f}%' if s3 is not None else 'Unavailable'}, "
                f"5Y = {f'{s5:.2f}%' if s5 is not None else 'Unavailable'}"
            )
            lines.append(
                f"- **Net Profit CAGR:** 3Y = {f'{p3:.2f}%' if p3 is not None else 'Unavailable'}, "
                f"5Y = {f'{p5:.2f}%' if p5 is not None else 'Unavailable'}"
            )
            lines.append(
                f"- **Latest Snapshot ({context.get('latest_fy') or 'N/A'}):** "
                f"ROE = {context.get('latest_roe') if context.get('latest_roe') is not None else 'N/A'}%, "
                f"ROCE = {context.get('latest_roce') if context.get('latest_roce') is not None else 'N/A'}%, "
                f"D/E = {context.get('latest_debt_to_equity') if context.get('latest_debt_to_equity') is not None else 'N/A'}, "
                f"PE = {context.get('latest_pe') if context.get('latest_pe') is not None else 'N/A'}"
            )
            if yearly:
                rev_pts = ", ".join(
                    f"{r['fy_label']}: ₹{r['revenue']:,.1f} Cr"
                    if r.get("revenue") is not None
                    else f"{r['fy_label']}: N/A"
                    for r in yearly
                )
                prof_pts = ", ".join(
                    f"{r['fy_label']}: ₹{r['net_profit']:,.1f} Cr"
                    if r.get("net_profit") is not None
                    else f"{r['fy_label']}: N/A"
                    for r in yearly
                )
                lines.append(f"- **Annual Revenue:** {rev_pts}")
                lines.append(f"- **Annual Net Profit:** {prof_pts}")
            company_sections.append("\n".join(lines))

    combined = company_sections + concept_sections
    if not combined:
        if has_ctx:
            name = context.get("company_name")
            sym = context.get("nse_symbol")
            combined.append(
                f"I have loaded verified fundamental data for **{name} ({sym})**.\n\n"
                "Try asking:\n"
                "- *Why did this company pass or fail the screening?*\n"
                "- *Explain the last five years of sales growth and financial trends.*\n"
                "- *What do ROE, ROCE, Debt/Equity, or PE vs PB mean?*"
            )
        else:
            combined.append(
                "Ask a financial concept question (e.g., *What does ROE mean?*, *What does ROCE indicate?*, "
                "*Why is Debt/Equity important?*, *Difference between PE and PB*), or select a company "
                "above to inspect its verified 5-year trends and screening outcome."
            )

    return "\n\n".join(combined)


class SmartFinancialAssistant:
    """Configurable AI assistant with safe deterministic fallback."""

    def __init__(self, settings: AppSettings | None = None) -> None:
        self.settings = settings or get_settings()

    def is_llm_configured(self) -> bool:
        return self.settings.ai_provider != "none" and bool(self.settings.ai_api_key.strip())

    def answer(self, question: str, context: dict[str, Any] | None = None) -> AssistantResponse:
        ctx = context or {"has_company_context": False}
        if not question.strip():
            return AssistantResponse(
                answer="Please enter a question about a financial metric or selected company.",
                mode="deterministic_fallback",
            )

        if self.is_llm_configured():
            try:
                if self.settings.ai_provider == "openai":
                    text = self._call_openai(question, ctx)
                    return AssistantResponse(answer=text, mode="openai")
                if self.settings.ai_provider == "gemini":
                    text = self._call_gemini(question, ctx)
                    return AssistantResponse(answer=text, mode="gemini")
            except Exception:
                # Fail gracefully back to deterministic verified explanation
                pass

        return AssistantResponse(
            answer=_deterministic_answer(question, ctx),
            mode="deterministic_fallback",
        )

    def _call_openai(self, question: str, context: dict[str, Any]) -> str:
        model = self.settings.ai_model or "gpt-4o-mini"
        payload = {
            "model": model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"Verified Application Context:\n{json.dumps(context, default=str)}\n\nQuestion: {question}",
                },
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.settings.ai_api_key}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=self.settings.ai_timeout_seconds) as client:
            resp = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            return str(data["choices"][0]["message"]["content"]).strip()

    def _call_gemini(self, question: str, context: dict[str, Any]) -> str:
        model = self.settings.ai_model or "gemini-2.0-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        prompt = (
            f"{SYSTEM_PROMPT}\n\n"
            f"Verified Application Context:\n{json.dumps(context, default=str)}\n\n"
            f"Question: {question}"
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.1},
        }
        with httpx.Client(timeout=self.settings.ai_timeout_seconds) as client:
            resp = client.post(url, params={"key": self.settings.ai_api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return str(data["candidates"][0]["content"]["parts"][0]["text"]).strip()
