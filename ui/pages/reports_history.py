"""Page 8: Reports & History Page."""

from __future__ import annotations

import json
from typing import Any, Callable

import streamlit as st

from ui.components import (
    render_context_strip,
    render_empty_analysis_state,
    render_interrupt_banner,
    render_page_header,
)


def render_reports_history_page(
    reset_session: Callable[[], None],
    navigate_to: Callable[[str], None],
) -> None:
    """Render report export tools, formatted brief preview, and session run history."""
    render_page_header(
        "Reports & History",
        "Export structured JSON and Markdown briefs or review runs from this session.",
    )

    if render_interrupt_banner():
        navigate_to("New Market Analysis")
        st.rerun()

    state: dict[str, Any] = st.session_state.get("graph_state") or {}
    report: dict[str, Any] | None = state.get("final_report")
    markdown_report: str = state.get("markdown_report") or ""
    history: list[dict[str, Any]] = st.session_state.get("run_history") or []

    if not report and not history:
        if render_empty_analysis_state("rep_empty_cta"):
            navigate_to("New Market Analysis")
            st.rerun()
        return

    if report:
        render_context_strip(state, st.session_state.get("last_updated"))

        a1, a2, a3 = st.columns(3)
        with a1:
            st.download_button(
                "Download JSON Report",
                data=json.dumps(report, indent=2),
                file_name="talent_market_brief.json",
                mime="application/json",
                use_container_width=True,
            )
        with a2:
            st.download_button(
                "Download Markdown Report",
                data=markdown_report,
                file_name="talent_market_brief.md",
                mime="text/markdown",
                use_container_width=True,
            )
        with a3:
            if st.button("Start New Analysis", type="primary", use_container_width=True, key="rep_new_btn"):
                reset_session()
                navigate_to("New Market Analysis")
                st.rerun()

        st.write("")
        tab_md, tab_json = st.tabs(["Markdown Brief", "Structured JSON"])
        with tab_md:
            with st.container(border=True):
                st.markdown(markdown_report)
        with tab_json:
            st.json(report)

    st.divider()
    st.markdown("### Session Run History")
    if not history:
        st.info("No previous runs recorded in this session yet.")
        return

    for idx, entry in enumerate(reversed(history)):
        run_num = len(history) - idx
        label = (
            f"Run #{run_num}: {entry['role']} — {entry['location']} "
            f"({entry['postings_count']} postings | {entry['timestamp']})"
        )
        with st.expander(label):
            st.write(
                f"**Experience:** {entry['experience']} | **Work Mode:** {entry['work_mode']} | "
                f"**Postings:** {entry['postings_count']}"
            )
            st.write(f"**Summary:** {entry['final_report'].get('summary', '')}")
            col_load, col_dl_json, col_dl_md = st.columns(3)
            with col_load:
                if st.button("Load Into Dashboard", key=f"hist_load_{entry['thread_id']}"):
                    st.session_state.graph_state = entry["graph_state"]
                    st.session_state.last_updated = entry["timestamp"]
                    st.session_state.phase = "results"
                    navigate_to("Overview")
                    st.rerun()
            with col_dl_json:
                st.download_button(
                    "JSON",
                    data=json.dumps(entry["final_report"], indent=2),
                    file_name=f"brief_{entry['thread_id']}.json",
                    mime="application/json",
                    key=f"hist_json_{entry['thread_id']}",
                )
            with col_dl_md:
                st.download_button(
                    "Markdown",
                    data=entry["markdown_report"],
                    file_name=f"brief_{entry['thread_id']}.md",
                    mime="text/markdown",
                    key=f"hist_md_{entry['thread_id']}",
                )
