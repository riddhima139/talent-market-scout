"""Page 1: Talent Market Overview Dashboard."""

from __future__ import annotations

from typing import Any, Callable
import html

import streamlit as st

from ui.charts import (
    build_employers_chart,
    build_location_chart,
    build_recency_chart,
    build_salary_band_chart,
    build_salary_histogram,
    build_skills_bar_chart,
)
from ui.components import (
    badge_html,
    render_context_strip,
    render_empty_analysis_state,
    render_interrupt_banner,
    render_kpi_grid,
    render_page_header,
)
from ui.helpers import compute_location_distribution, extract_posting_salary_midpoints


def render_overview_page(navigate_to: Callable[[str], None]) -> None:
    """Render the executive Talent Market Overview dashboard."""
    top_left, top_right = st.columns([4, 1.3], vertical_alignment="center")
    with top_left:
        render_page_header(
            "Talent Market Overview",
            "Understand hiring demand, compensation trends and skill requirements.",
        )
    with top_right:
        if st.button("New Market Analysis", type="primary", use_container_width=True, key="ov_new_btn"):
            navigate_to("New Market Analysis")
            st.rerun()

    if render_interrupt_banner():
        navigate_to("New Market Analysis")
        st.rerun()

    state: dict[str, Any] = st.session_state.get("graph_state") or {}
    report = state.get("final_report")
    analysis: dict[str, Any] = state.get("analysis_results") or {}
    postings: list[dict[str, Any]] = state.get("job_postings") or []
    errors: list[str] = state.get("error_messages") or []

    if errors and report is None:
        st.error("The previous run encountered upstream errors before completing:")
        for err in errors:
            st.write(f"- {err}")
        return

    if not report:
        if render_empty_analysis_state("ov_empty_cta"):
            navigate_to("New Market Analysis")
            st.rerun()
        return

    render_context_strip(state, st.session_state.get("last_updated"))

    outlook = report.get("hiring_outlook", {})
    outlook_rating = outlook.get("rating", "Competitive")
    outlook_reason = outlook.get("reason", "")
    summary_text = report.get("summary", "")

    st.markdown(
        f'<div class="tms-surface-card">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;margin-bottom:0.45rem;">'
        f'<span class="tms-card-title" style="margin:0;">Executive Market Snapshot</span>'
        f'{badge_html(f"Outlook: {outlook_rating}", kind="auto" if outlook_rating != "Hard to fill" else "red")}'
        f'</div>'
        f'<p class="tms-card-body">{html.escape(summary_text)}</p>'
        f'<p class="tms-muted" style="margin-top:0.5rem;margin-bottom:0;">{html.escape(outlook_reason)}</p>'
        f'</div>',
        unsafe_allow_html=True,
    )

    act_col1, act_col2, _ = st.columns([1.2, 1.2, 3])
    with act_col1:
        if st.button("View AI Insights", key="ov_go_insights", use_container_width=True):
            navigate_to("AI Insights & Recommendations")
            st.rerun()
    with act_col2:
        if st.button("Export Brief (JSON/MD)", key="ov_go_reports", use_container_width=True):
            navigate_to("Reports & History")
            st.rerun()

    st.write("")

    demand = analysis.get("demand", {})
    salary = analysis.get("salary", {})
    skills = analysis.get("skills", {})

    total_postings = int(demand.get("total_postings", 0))
    curr = salary.get("currency")
    med = salary.get("median_annual")
    median_str = f"{curr} {med:,.0f}" if (curr and med is not None) else "Not disclosed"
    disc_pct = salary.get("disclosed_percentage")
    disc_str = f"{disc_pct:.1f}%" if disc_pct is not None else "0.0%"

    distinct_companies = len(
        {(job.get("company") or "").strip() for job in postings if (job.get("company") or "").strip()}
    )
    top_skills = skills.get("top_skills", [])
    retries = int(state.get("retry_count", 0))
    if total_postings >= 20:
        quality_label = "Strong"
        quality_sub = f"{total_postings} postings (retries: {retries}/2)"
    elif total_postings >= 10:
        quality_label = "Moderate"
        quality_sub = f"{total_postings} postings (retries: {retries}/2)"
    else:
        quality_label = "Limited"
        quality_sub = f"{total_postings} postings (retries: {retries}/2)"

    # 6 Equal-Height KPI Cards in CSS Grid
    render_kpi_grid(
        [
            ("Unique Postings", str(total_postings), "Relevant deduplicated ads", "DB"),
            ("Median Salary", median_str, "Annualized benchmark", "$"),
            ("Hiring Companies", str(distinct_companies), "Distinct employers", "CO"),
            ("Salary Disclosure", disc_str, f"{salary.get('postings_with_salary', 0)} with salary", "%"),
            ("Skills Identified", str(len(top_skills)), "Tracked canonical skills", "SK"),
            ("Data Coverage", quality_label, quality_sub, "QA"),
        ]
    )

    st.write("")

    # Charts Row 1: Salary Distribution Histogram + Salary Range Comparison
    r1_left, r1_right = st.columns(2)
    with r1_left:
        with st.container(border=True):
            midpoints = extract_posting_salary_midpoints(postings, currency_filter=curr)
            fig_hist = build_salary_histogram(midpoints, curr)
            if fig_hist:
                st.plotly_chart(fig_hist, use_container_width=True)
            else:
                st.info("Salary distribution histogram unavailable: no disclosed salaries in current sample.")
    with r1_right:
        with st.container(border=True):
            fig_band = build_salary_band_chart(salary)
            if fig_band:
                st.plotly_chart(fig_band, use_container_width=True)
            else:
                st.info("Salary range comparison unavailable: insufficient salary disclosures.")

    # Charts Row 2: Most Demanded Skills + Posting Recency
    r2_left, r2_right = st.columns(2)
    with r2_left:
        with st.container(border=True):
            fig_skills = build_skills_bar_chart(top_skills)
            if fig_skills:
                st.plotly_chart(fig_skills, use_container_width=True)
            else:
                st.info("No canonical skills identified in the fetched job descriptions.")
    with r2_right:
        with st.container(border=True):
            fig_recency = build_recency_chart(demand.get("recency", {}))
            if fig_recency:
                st.plotly_chart(fig_recency, use_container_width=True)
            else:
                st.info("No posting recency data available.")

    # Charts Row 3: Top Hiring Companies + Location Distribution
    r3_left, r3_right = st.columns(2)
    with r3_left:
        with st.container(border=True):
            fig_emp = build_employers_chart(demand.get("top_employers", []))
            if fig_emp:
                st.plotly_chart(fig_emp, use_container_width=True)
            else:
                st.info("No employer distribution data available.")
    with r3_right:
        with st.container(border=True):
            loc_dist = compute_location_distribution(postings)
            fig_loc = build_location_chart(loc_dist)
            if fig_loc:
                st.plotly_chart(fig_loc, use_container_width=True)
            else:
                st.info("No location distribution data available.")
