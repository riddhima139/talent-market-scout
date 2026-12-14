"""Page 5: Hiring Demand Analysis Page."""

from __future__ import annotations

from typing import Any, Callable

import pandas as pd
import streamlit as st

from ui.charts import build_employers_chart, build_location_chart, build_recency_chart
from ui.components import (
    render_context_strip,
    render_empty_analysis_state,
    render_interrupt_banner,
    render_kpi_grid,
    render_page_header,
)
from ui.helpers import compute_location_distribution


def render_hiring_demand_page(navigate_to: Callable[[str], None]) -> None:
    """Render employer demand, posting recency, and location distributions."""
    render_page_header(
        "Hiring Demand",
        "Employer hiring velocity, active advertisers, and geographic distribution.",
    )

    if render_interrupt_banner():
        navigate_to("New Market Analysis")
        st.rerun()

    state: dict[str, Any] = st.session_state.get("graph_state") or {}
    analysis: dict[str, Any] = state.get("analysis_results") or {}
    postings: list[dict[str, Any]] = state.get("job_postings") or []

    if not state.get("final_report"):
        if render_empty_analysis_state("dem_empty_cta"):
            navigate_to("New Market Analysis")
            st.rerun()
        return

    render_context_strip(state, st.session_state.get("last_updated"))

    demand = analysis.get("demand", {})
    recency = demand.get("recency", {})
    top_employers = demand.get("top_employers", [])
    total = int(demand.get("total_postings", 0))
    recent_30 = int(recency.get("last_7_days", 0)) + int(recency.get("last_30_days", 0))
    distinct_employers = len(
        {(j.get("company") or "").strip() for j in postings if (j.get("company") or "").strip()}
    )
    loc_dist = compute_location_distribution(postings)

    st.info(
        "**Demand vs. Candidate Supply:** The metrics on this page measure **observed job-posting demand** "
        "(active employer advertisements on Adzuna). Job advertisements alone do not measure the number of available candidates."
    )

    top_loc = loc_dist[0]["location"] if loc_dist else "N/A"
    render_kpi_grid(
        [
            ("Relevant Postings", str(total), "Unique deduplicated ads", "AD"),
            ("Posted ≤ 30 Days", str(recent_30), f"{recency.get('last_7_days', 0)} within 7 days", "30D"),
            ("Active Employers", str(distinct_employers), "Named hiring companies", "CO"),
            ("Top Location", top_loc, f"{loc_dist[0]['posting_count']} posting(s)" if loc_dist else "", "LOC"),
        ]
    )

    st.write("")
    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            fig_rec = build_recency_chart(recency)
            if fig_rec:
                st.plotly_chart(fig_rec, use_container_width=True)
            else:
                st.info("Posting recency distribution unavailable.")
    with c2:
        with st.container(border=True):
            fig_emp = build_employers_chart(top_employers)
            if fig_emp:
                st.plotly_chart(fig_emp, use_container_width=True)
            else:
                st.info("No employer distribution available.")

    c3, c4 = st.columns(2)
    with c3:
        with st.container(border=True):
            fig_loc = build_location_chart(loc_dist)
            if fig_loc:
                st.plotly_chart(fig_loc, use_container_width=True)
            else:
                st.info("No location breakdown available.")
    with c4:
        with st.container(border=True):
            st.markdown("**Employer-Wise Job Distribution**")
            if top_employers:
                emp_df = pd.DataFrame(top_employers)
                emp_df.columns = ["Employer", "Postings"]
                st.dataframe(emp_df, use_container_width=True, hide_index=True)
            else:
                st.info("No named employers found in current postings.")

    observations = demand.get("demand_observations", [])
    if observations:
        with st.container(border=True):
            st.markdown("**Observed Demand Notes**")
            for obs in observations:
                st.write(f"- {obs}")
