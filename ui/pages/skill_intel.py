"""Page 4: Skill Intelligence Page."""

from __future__ import annotations

from typing import Any, Callable

import pandas as pd
import streamlit as st

from ui.charts import (
    build_skill_category_chart,
    build_skill_combinations_chart,
    build_skills_bar_chart,
)
from ui.components import (
    render_context_strip,
    render_empty_analysis_state,
    render_interrupt_banner,
    render_kpi_grid,
    render_page_header,
)
from ui.helpers import (
    classify_skill_category,
    compute_skill_combinations,
    format_salary_display,
)


def render_skill_intelligence_page(navigate_to: Callable[[str], None]) -> None:
    """Render skill demand analytics, categories, combinations, and posting drilldown."""
    render_page_header(
        "Skill Intelligence",
        "Analyze technical and non-technical skill frequency, combinations, and supporting postings.",
    )

    if render_interrupt_banner():
        navigate_to("New Market Analysis")
        st.rerun()

    state: dict[str, Any] = st.session_state.get("graph_state") or {}
    analysis: dict[str, Any] = state.get("analysis_results") or {}
    postings: list[dict[str, Any]] = state.get("job_postings") or []

    if not state.get("final_report"):
        if render_empty_analysis_state("sk_empty_cta"):
            navigate_to("New Market Analysis")
            st.rerun()
        return

    render_context_strip(state, st.session_state.get("last_updated"))

    skills_data = analysis.get("skills", {})
    top_skills: list[dict[str, Any]] = skills_data.get("top_skills", [])

    if not top_skills:
        st.info("No canonical skills were identified in the analyzed job descriptions.")
        return

    tech_count = sum(1 for s in top_skills if classify_skill_category(s["skill"]) == "Technical")
    nontech_count = sum(1 for s in top_skills if classify_skill_category(s["skill"]) == "Non-Technical")
    top_skill = top_skills[0]

    render_kpi_grid(
        [
            ("Unique Skills", str(len(top_skills)), "Canonical skills tracked", "SK"),
            ("Top Demanded Skill", top_skill["skill"], f"{top_skill['posting_count']} postings ({top_skill['percentage']}%)", "#1"),
            ("Technical Skills", str(tech_count), "Tools, languages & cloud", "TC"),
            ("Non-Technical Skills", str(nontech_count), "Leadership, Agile, comms", "NT"),
        ]
    )

    st.write("")

    # Interactive category filter
    cat_filter = st.radio(
        "Filter by Skill Category",
        options=["All", "Technical", "Non-Technical"],
        horizontal=True,
        key="sk_cat_filter",
    )
    visible_skills = (
        top_skills
        if cat_filter == "All"
        else [s for s in top_skills if classify_skill_category(s["skill"]) == cat_filter]
    )

    c_left, c_right = st.columns([1.35, 1])
    with c_left:
        with st.container(border=True):
            fig_bar = build_skills_bar_chart(visible_skills, limit=15)
            if fig_bar:
                st.plotly_chart(fig_bar, use_container_width=True)
            else:
                st.info("No skills match the selected category.")
    with c_right:
        with st.container(border=True):
            cat_mentions = {
                "Technical": sum(
                    s["posting_count"] for s in top_skills if classify_skill_category(s["skill"]) == "Technical"
                ),
                "Non-Technical": sum(
                    s["posting_count"] for s in top_skills if classify_skill_category(s["skill"]) == "Non-Technical"
                ),
            }
            fig_cat = build_skill_category_chart(cat_mentions)
            if fig_cat:
                st.plotly_chart(fig_cat, use_container_width=True)

    c2_left, c2_right = st.columns(2)
    with c2_left:
        with st.container(border=True):
            combos = compute_skill_combinations(top_skills)
            fig_combo = build_skill_combinations_chart(combos)
            if fig_combo:
                st.plotly_chart(fig_combo, use_container_width=True)
            else:
                st.info("Insufficient co-occurring skills to plot combinations.")
    with c2_right:
        with st.container(border=True):
            st.markdown("**Skill Frequency Table**")
            table_rows = [
                {
                    "Skill": item["skill"],
                    "Category": classify_skill_category(item["skill"]),
                    "Postings": item["posting_count"],
                    "% of Postings": f"{item['percentage']}%",
                }
                for item in visible_skills
            ]
            st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

    # Interactive Drilldown: Select a skill -> show supporting job postings
    with st.container(border=True):
        st.markdown("**Inspect Supporting Job Postings by Skill**")
        skill_names = [item["skill"] for item in visible_skills]
        if skill_names:
            selected_skill_name = st.selectbox("Select a skill", options=skill_names, key="sk_drilldown")
            selected_item = next(
                (s for s in visible_skills if s["skill"] == selected_skill_name),
                visible_skills[0],
            )
            id_set = set(selected_item.get("posting_ids") or [])
            matching_jobs = [j for j in postings if str(j.get("job_id")) in id_set]

            st.caption(
                f"Showing {len(matching_jobs)} posting(s) mentioning **{selected_skill_name}**."
            )
            for job in matching_jobs[:15]:
                with st.expander(
                    f"{job.get('title', 'Untitled')} — {job.get('company') or 'Confidential'} "
                    f"({job.get('location') or 'Unspecified'})"
                ):
                    st.write(f"**Salary:** {format_salary_display(job)} | **Posted:** {job.get('posted_at') or 'Unknown'}")
                    st.write(job.get("description") or "No description snippet provided.")
                    if job.get("job_url"):
                        st.link_button("View Original Posting", job["job_url"])
