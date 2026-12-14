"""Page 6: Interactive Job Explorer."""

from __future__ import annotations

import math
from typing import Any, Callable

import pandas as pd
import streamlit as st

from ui.components import (
    render_context_strip,
    render_empty_analysis_state,
    render_interrupt_banner,
    render_page_header,
)
from ui.helpers import enrich_postings_with_skills, format_salary_display


def render_job_explorer_page(navigate_to: Callable[[str], None]) -> None:
    """Render searchable, filterable, sortable, and paginated real job postings."""
    render_page_header(
        "Job Explorer",
        "Inspect individual real job postings retrieved from the Adzuna API.",
    )

    if render_interrupt_banner():
        navigate_to("New Market Analysis")
        st.rerun()

    state: dict[str, Any] = st.session_state.get("graph_state") or {}
    raw_postings: list[dict[str, Any]] = state.get("job_postings") or []

    if not state.get("final_report") and not raw_postings:
        if render_empty_analysis_state("exp_empty_cta"):
            navigate_to("New Market Analysis")
            st.rerun()
        return

    render_context_strip(state, st.session_state.get("last_updated"))

    if not raw_postings:
        st.info("Zero job postings were collected in this analysis run.")
        return

    postings = enrich_postings_with_skills(raw_postings)

    # Search, Filter & Sort Toolbar
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([1.6, 1.1, 1.1, 1.1])
        with c1:
            search_query = st.text_input(
                "Search postings",
                placeholder="Search title, company, or description...",
                key="exp_search",
            )
        with c2:
            all_locations = sorted({(j.get("location") or "Unspecified").strip() for j in postings})
            loc_filter = st.selectbox("Location", options=["All"] + all_locations, key="exp_loc")
        with c3:
            all_skills = sorted({sk for j in postings for sk in j.get("_skills", [])})
            skill_filter = st.selectbox("Required skill", options=["All"] + all_skills, key="exp_skill")
        with c4:
            sort_by = st.selectbox(
                "Sort by",
                options=["Posting Date (Newest)", "Salary (Highest)", "Job Title (A–Z)"],
                key="exp_sort",
            )

        f_col1, f_col2 = st.columns([2, 1])
        with f_col1:
            salary_only = st.checkbox("Show only postings with salary data", value=False, key="exp_sal_only")
        with f_col2:
            page_size = st.selectbox("Rows per page", options=[10, 25, 50], index=0, key="exp_page_size")

    # Apply filters
    filtered = postings
    if search_query.strip():
        q = search_query.strip().lower()
        filtered = [
            j
            for j in filtered
            if q in (j.get("title") or "").lower()
            or q in (j.get("company") or "").lower()
            or q in (j.get("description") or "").lower()
        ]
    if loc_filter != "All":
        filtered = [j for j in filtered if (j.get("location") or "Unspecified").strip() == loc_filter]
    if skill_filter != "All":
        filtered = [j for j in filtered if skill_filter in j.get("_skills", [])]
    if salary_only:
        filtered = [
            j for j in filtered if j.get("salary_min") is not None or j.get("salary_max") is not None
        ]

    # Sort
    if sort_by == "Posting Date (Newest)":
        filtered.sort(key=lambda j: str(j.get("posted_at") or ""), reverse=True)
    elif sort_by == "Salary (Highest)":
        filtered.sort(
            key=lambda j: float(j.get("salary_max") or j.get("salary_min") or -1),
            reverse=True,
        )
    else:
        filtered.sort(key=lambda j: (j.get("title") or "").lower())

    total_matches = len(filtered)
    if total_matches == 0:
        st.info("No postings match the current filters.")
        return

    total_pages = max(1, math.ceil(total_matches / page_size))
    p_col1, p_col2 = st.columns([3, 1])
    with p_col1:
        st.caption(f"Showing **{total_matches}** matching job postings (Page size: {page_size})")
    with p_col2:
        current_page = int(
            st.number_input("Page", min_value=1, max_value=total_pages, value=1, step=1, key="exp_page")
        )

    start_idx = (current_page - 1) * page_size
    page_items = filtered[start_idx : start_idx + page_size]

    # Summary Table
    table_rows = [
        {
            "Job Title": j.get("title") or "Untitled",
            "Company": j.get("company") or "Confidential",
            "Location": j.get("location") or "Unspecified",
            "Salary": format_salary_display(j),
            "Posting Date": str(j.get("posted_at") or "Unknown")[:10],
            "Skills": ", ".join(j.get("_skills", [])[:5]) or "—",
            "Job Source": "Adzuna",
        }
        for j in page_items
    ]
    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

    # Expandable Posting Details with Original Links
    st.markdown("#### Posting Details")
    for job in page_items:
        title = job.get("title") or "Untitled"
        company = job.get("company") or "Confidential"
        loc = job.get("location") or "Unspecified"
        with st.expander(f"{title} — {company} ({loc})"):
            m1, m2, m3 = st.columns(3)
            with m1:
                st.write(f"**Salary:** {format_salary_display(job)}")
            with m2:
                st.write(f"**Posted:** {str(job.get('posted_at') or 'Unknown')[:10]}")
            with m3:
                st.write("**Source:** Adzuna")
            skills_list = job.get("_skills", [])
            if skills_list:
                st.write(f"**Extracted Skills:** {', '.join(skills_list)}")
            st.write(job.get("description") or "No description snippet provided by Adzuna.")
            if job.get("job_url"):
                st.link_button("Open Original Job Listing", job["job_url"])
