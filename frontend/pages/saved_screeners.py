"""Module: Saved Screeners management (Load, Rename, Delete, Inspect)."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from sqlalchemy.orm import Session

from backend.services.screener_service import (
    delete_strategy,
    list_strategies,
    rename_strategy,
    strategy_model_to_spec,
)
from frontend.components.ui_helpers import render_database_provenance_banner


def render_saved_screeners(session: Session) -> None:
    st.title("Saved Screeners")
    st.caption("Manage, load, rename, or remove saved fundamental screening strategies.")
    render_database_provenance_banner(session)

    strategies = list_strategies(session)
    if not strategies:
        st.info("No saved strategies found. Create and save one in the Stock Screener.")
        return

    for strat in strategies:
        spec = strategy_model_to_spec(strat)
        with st.expander(
            f"{strat.name}  ({'Default' if strat.is_default else 'Custom'} | {strat.logical_operator} | {len(spec.conditions)} rules)",
            expanded=strat.is_default,
        ):
            st.write(strat.description or "No description provided.")
            if spec.conditions:
                cond_rows = [
                    {
                        "Metric": c.metric_key,
                        "Operator": c.operator,
                        "Min": c.threshold_min,
                        "Max": c.threshold_max,
                        "Lookback (Y)": c.lookback_years,
                        "Missing Policy": c.missing_policy,
                    }
                    for c in spec.conditions
                ]
                st.dataframe(pd.DataFrame(cond_rows), use_container_width=True, hide_index=True)

            c1, c2, c3 = st.columns([1.2, 2.2, 1])
            with c1:
                if st.button(
                    "Load in Screener", key=f"load_strat_{strat.id}", use_container_width=True
                ):
                    st.session_state["screener_strategy"] = spec
                    st.session_state["extra_conditions"] = []
                    st.session_state["active_page"] = "Stock Screener"
                    st.rerun()
            with c2:
                new_name = st.text_input(
                    "Rename",
                    value=strat.name,
                    key=f"rename_input_{strat.id}",
                    label_visibility="collapsed",
                )
                if (
                    st.button("Save New Name", key=f"rename_btn_{strat.id}")
                    and new_name.strip()
                    and new_name.strip() != strat.name
                ):
                    rename_strategy(session, strat.id, new_name.strip())
                    st.success(f"Renamed to '{new_name.strip()}'.")
                    st.rerun()
            with c3:
                if st.button(
                    "Delete",
                    key=f"del_strat_{strat.id}",
                    disabled=strat.is_default,
                    use_container_width=True,
                ):
                    delete_strategy(session, strat.id)
                    st.success(f"Deleted strategy '{strat.name}'.")
                    st.rerun()
