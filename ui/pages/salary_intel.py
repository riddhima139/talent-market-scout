"""Page 3: Salary Intelligence Page."""

from __future__ import annotations

from typing import Any, Callable

import pandas as pd
import streamlit as st

from services.salary_analysis import analyze_salaries
from ui.charts import build_salary_band_chart, build_salary_histogram
from ui.components import (
    render_context_strip,
    render_empty_analysis_state,
    render_interrupt_banner,
    render_kpi_grid,
    render_page_header,
)
from ui.helpers import extract_posting_salary_midpoints


def render_salary_intelligence_page(navigate_to: Callable[[str], None]) -> None:
    """Render compensation analytics, interactive filters, and salary band charts."""
    render_page_header(
        "Salary Intelligence",
        "Annualized compensation benchmarks, percentile spreads, and disclosure transparency.",
    )

    if render_interrupt_banner():
        navigate_to("New Market Analysis")
        st.rerun()

    state: dict[str, Any] = st.session_state.get("graph_state") or {}
    postings: list[dict[str, Any]] = state.get("job_postings") or []
    analysis: dict[str, Any] = state.get("analysis_results") or {}

    if not state.get("final_report"):
        if render_empty_analysis_state("sal_empty_cta"):
            navigate_to("New Market Analysis")
            st.rerun()
        return

    render_context_strip(state, st.session_state.get("last_updated"))

    # Interactive Filters grounded in available posting attributes
    with st.container(border=True):
        st.markdown("**Filter Compensation Data**")
        f1, f2, f3, f4 = st.columns([1.4, 1.2, 1.0, 1.1])
        with f1:
            title_filter = st.text_input("Job title keyword", placeholder="Filter by title...", key="sal_title_filter")
        with f2:
            locations = sorted({(j.get("location") or "Unspecified").strip() for j in postings})
            loc_choice = st.selectbox("Location", options=["All"] + locations, key="sal_loc_filter")
        with f3:
            currencies = sorted({j["currency"] for j in postings if j.get("currency")})
            default_curr = state.get("currency", "USD")
            curr_options = ["All"] + currencies if currencies else ["All"]
            curr_choice = st.selectbox("Salary currency", options=curr_options, key="sal_curr_filter")
        with f4:
            exp_keyword = st.selectbox(
                "Experience mention in title",
                options=["All", "Senior / Sr", "Mid / II", "Junior / Entry", "Lead / Staff"],
                key="sal_exp_filter",
            )
        disclosed_only = st.checkbox(
            "Exclude Adzuna predicted salary estimates (show employer-disclosed only)",
            value=False,
            key="sal_disclosed_only",
        )

    filtered = list(postings)
    if title_filter.strip():
        q = title_filter.strip().lower()
        filtered = [j for j in filtered if q in (j.get("title") or "").lower()]
    if loc_choice != "All":
        filtered = [j for j in filtered if (j.get("location") or "Unspecified").strip() == loc_choice]
    if exp_keyword != "All":
        tokens = [t.strip().lower() for t in exp_keyword.split("/")]
        filtered = [
            j for j in filtered if any(tok in (j.get("title") or "").lower() for tok in tokens)
        ]
    if disclosed_only:
        filtered = [j for j in filtered if j.get("salary_is_predicted") is not True]

    # Reuse backend salary analyzer directly on filtered slice if filters active, else backend result
    filters_active = any(
        [title_filter.strip(), loc_choice != "All", curr_choice != "All", exp_keyword != "All", disclosed_only]
    )
    target_currency = default_curr if curr_choice == "All" else curr_choice
    sal_stats = (
        analyze_salaries(filtered, preferred_currency=target_currency)
        if filters_active
        else analysis.get("salary", {})
    )

    curr = sal_stats.get("currency")
    with_sal = int(sal_stats.get("postings_with_salary", 0))
    total_filtered = len(filtered)

    st.info(
        f"Showing compensation metrics across **{with_sal}** postings with valid salary data "
        f"out of **{total_filtered}** matching postings. Missing salaries are excluded and never treated as zero."
    )

    def _fmt(val: Any) -> str:
        return f"{curr} {val:,.0f}" if (curr and val is not None) else "Unavailable"

    disc_pct = sal_stats.get("disclosed_percentage")
    disc_str = f"{disc_pct:.1f}%" if disc_pct is not None else "0.0%"

    render_kpi_grid(
        [
            ("Minimum", _fmt(sal_stats.get("min_annual")), "Lowest observed annual", "MIN"),
            ("25th Percentile", _fmt(sal_stats.get("p25_annual")), "Lower quartile", "P25"),
            ("Median", _fmt(sal_stats.get("median_annual")), "Market midpoint", "MED"),
            ("75th Percentile", _fmt(sal_stats.get("p75_annual")), "Upper quartile", "P75"),
            ("Maximum", _fmt(sal_stats.get("max_annual")), "Highest observed annual", "MAX"),
            ("Disclosure Rate", disc_str, f"{with_sal} of {total_filtered} ads", "%"),
        ]
    )

    st.write("")
    ch1, ch2 = st.columns(2)
    with ch1:
        with st.container(border=True):
            mids = extract_posting_salary_midpoints(filtered, currency_filter=curr)
            fig_hist = build_salary_histogram(mids, curr)
            if fig_hist:
                st.plotly_chart(fig_hist, use_container_width=True)
            else:
                st.info("No salary observations available for the selected filters.")
    with ch2:
        with st.container(border=True):
            fig_band = build_salary_band_chart(sal_stats)
            if fig_band:
                st.plotly_chart(fig_band, use_container_width=True)
            else:
                st.info("Insufficient salary benchmarks to display bands.")

    # Employer-level salary comparison table where data exists
    salary_rows = [
        {
            "Company": j.get("company") or "Unspecified",
            "Title": j.get("title") or "",
            "Location": j.get("location") or "Unspecified",
            "Min Annual": j.get("salary_min"),
            "Max Annual": j.get("salary_max"),
            "Currency": j.get("currency"),
            "Type": "Predicted" if j.get("salary_is_predicted") else "Disclosed",
        }
        for j in filtered
        if (j.get("salary_min") is not None or j.get("salary_max") is not None)
        and (curr is None or j.get("currency") == curr)
    ]
    with st.container(border=True):
        st.markdown("**Postings with Compensation Data**")
        if salary_rows:
            st.dataframe(pd.DataFrame(salary_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No postings with salary data match the current filter selection.")

    assumptions = sal_stats.get("assumptions", [])
    if assumptions:
        with st.expander("Compensation Methodology & Assumptions", expanded=True):
            for note in assumptions:
                st.write(f"- {note}")
