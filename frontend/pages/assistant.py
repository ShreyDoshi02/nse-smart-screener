"""Module 7: Smart Financial Assistant (Educational & Deterministic Fallback)."""

from __future__ import annotations

import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.services.screener_service import get_company_detail
from core.config import FormulaConfig
from core.explanation_engine import build_assistant_context
from core.screening_engine import ScreeningStrategySpec
from database.models import Company
from integrations.ai.assistant import EDUCATIONAL_DISCLAIMER, SmartFinancialAssistant


def render_assistant(
    session: Session,
    active_strategy: ScreeningStrategySpec,
    formula_config: FormulaConfig,
) -> None:
    st.title("Smart Financial Assistant")
    st.caption(
        "Educational explanations grounded strictly in verified database calculations. "
        "Works 100% offline with or without an AI API key."
    )

    assistant = SmartFinancialAssistant()
    mode_label = (
        f"Configured AI Provider: `{assistant.settings.ai_provider}` (with deterministic fallback)"
        if assistant.is_llm_configured()
        else "Offline Deterministic Mode (no AI API key configured)"
    )
    st.info(mode_label)

    companies = session.scalars(
        select(Company).where(Company.is_active.is_(True)).order_by(Company.nse_symbol)
    ).all()
    sym_options = ["(General Financial Education — No Company Selected)"] + [
        f"{c.nse_symbol} — {c.company_name}" for c in companies
    ]
    selected = st.selectbox("Optional Company Context", options=sym_options)

    ctx: dict = {"has_company_context": False}
    if selected != "(General Financial Education — No Company Selected)":
        sym = selected.split(" — ")[0].strip()
        detail = get_company_detail(
            session, sym, strategy=active_strategy, formula_config=formula_config
        )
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

    if "assistant_history" not in st.session_state:
        st.session_state["assistant_history"] = []

    st.markdown("**Suggested Questions:**")
    presets = [
        "What does ROE mean?",
        "What does ROCE indicate?",
        "Why is debt/equity important?",
        "What is the difference between PE and PB?",
        "Why did this company pass or fail the screening?",
        "Explain the last five years of sales growth and trends.",
    ]
    p_cols = st.columns(3)
    chosen_preset = None
    for idx, q_text in enumerate(presets):
        if p_cols[idx % 3].button(q_text, key=f"preset_q_{idx}", use_container_width=True):
            chosen_preset = q_text

    user_q = st.chat_input(
        "Ask an educational question about financial ratios or the selected company..."
    )
    active_q = chosen_preset or user_q

    if active_q:
        reply = assistant.answer(active_q, ctx)
        st.session_state["assistant_history"].append(
            {"question": active_q, "answer": reply.answer, "mode": reply.mode}
        )

    for entry in reversed(st.session_state["assistant_history"][-8:]):
        with st.chat_message("user"):
            st.write(entry["question"])
        with st.chat_message("assistant"):
            st.markdown(entry["answer"])
            st.caption(f"Mode: `{entry['mode']}` | {EDUCATIONAL_DISCLAIMER}")
