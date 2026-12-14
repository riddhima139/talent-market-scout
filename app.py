"""Talent Market Scout — AI-Powered Talent Intelligence Platform."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import streamlit as st

from agent.graph import build_graph, get_checkpointer, get_store
from config import get_logger, load_settings, setup_logging
from ui.charts import build_salary_band_chart, build_skills_bar_chart
from ui.pages.ai_insights import render_ai_insights_page
from ui.pages.hiring_demand import render_hiring_demand_page
from ui.pages.job_explorer import render_job_explorer_page
from ui.pages.new_analysis import render_new_analysis_page
from ui.pages.overview import render_overview_page
from ui.pages.reports_history import render_reports_history_page
from ui.pages.salary_intel import render_salary_intelligence_page
from ui.pages.skill_intel import render_skill_intelligence_page
from ui.styles import SAAS_CSS

setup_logging()
logger = get_logger(__name__)

APP_VERSION = "v2.0.0"
PROJECT_LABEL = "Joveo AI Enablement"

NAV_ITEMS: list[str] = [
    "Overview",
    "New Market Analysis",
    "Salary Intelligence",
    "Skill Intelligence",
    "Hiring Demand",
    "Job Explorer",
    "AI Insights & Recommendations",
    "Reports & History",
]

NODE_LABELS: dict[str, str] = {
    "intake_node": "Understanding hiring request",
    "assess_clarity_node": "Checking request clarity",
    "clarification_node": "Collecting clarification answers",
    "search_planning_node": "Planning search",
    "plan_approval_node": "Reviewing & approving search plan",
    "fetch_jobs_node": "Fetching job postings",
    "check_postings_node": "Removing duplicates & checking volume",
    "broaden_search_node": "Broadening search scope (retry)",
    "prepare_analysis_node": "Preparing parallel skill batches",
    "extract_skill_batch_node": "Extracting skills from batch",
    "analysis_node": "Analyzing salary & identifying skills",
    "report_node": "Generating market report",
}


@st.cache_resource
def get_scout_store():
    """Create and cache the LangGraph InMemoryStore across runs and reruns."""
    return get_store()


@st.cache_resource
def get_scout_graph():
    """Compile and cache the LangGraph StateGraph with MemorySaver and Store across reruns."""
    return build_graph(get_checkpointer(), store=get_scout_store())


def _init_session_state() -> None:
    """Initialize Streamlit session state for persistent HITL and navigation."""
    defaults: dict[str, Any] = {
        "thread_id": f"scout-{uuid.uuid4().hex[:12]}",
        "phase": "request",
        "active_page": "Overview",
        "execution_logs": [],
        "completed_nodes": [],
        "interrupt_payload": None,
        "graph_state": None,
        "pending_input": None,
        "last_updated": None,
        "run_history": [],
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _reset_session() -> None:
    """Reset active run state and generate a new thread_id while preserving run_history."""
    st.session_state.thread_id = f"scout-{uuid.uuid4().hex[:12]}"
    st.session_state.phase = "request"
    st.session_state.execution_logs = []
    st.session_state.completed_nodes = []
    st.session_state.interrupt_payload = None
    st.session_state.graph_state = None
    st.session_state.pending_input = None


def _navigate_to(page: str) -> None:
    """Queue navigation to a target page without resetting graph or interrupt state."""
    if page in NAV_ITEMS:
        st.session_state.active_page = page
        st.session_state._pending_nav = page


def _render_skills_chart(top_skills: list[dict[str, Any]]) -> None:
    """Render skills bar chart (used by components & test suites)."""
    fig = build_skills_bar_chart(top_skills)
    if fig is not None:
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No skill demand data available for the analyzed postings.")


def _render_salary_chart(salary: dict[str, Any]) -> None:
    """Render salary band chart (used by components & test suites)."""
    fig = build_salary_band_chart(salary)
    if fig is not None:
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Salary distribution chart unavailable: no disclosed salaries in the analyzed postings.")


def _record_run_history(state: dict[str, Any]) -> None:
    """Save a completed analysis run into session run_history once per thread_id."""
    report = state.get("final_report")
    if not report:
        return
    tid = st.session_state.thread_id
    history: list[dict[str, Any]] = st.session_state.get("run_history") or []
    if any(entry.get("thread_id") == tid for entry in history):
        return

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    st.session_state.last_updated = timestamp
    history.append(
        {
            "thread_id": tid,
            "timestamp": timestamp,
            "role": state.get("resolved_role") or state.get("role", ""),
            "location": state.get("resolved_location") or state.get("location", ""),
            "experience": state.get("experience", ""),
            "work_mode": state.get("work_mode", ""),
            "postings_count": len(state.get("job_postings") or []),
            "final_report": report,
            "markdown_report": state.get("markdown_report") or "",
            "graph_state": state,
        }
    )
    st.session_state.run_history = history


def _run_graph_stream(payload: Any) -> None:
    """Stream LangGraph execution with persistent thread_id and handle interrupt()."""
    graph = get_scout_graph()
    config = {"configurable": {"thread_id": st.session_state.thread_id}}

    with st.status("Executing Talent Market Intelligence Agent...", expanded=True) as status_box:
        for event in graph.stream(payload, config=config, stream_mode="updates"):
            for node_name in event.keys():
                if node_name == "__interrupt__":
                    continue
                if node_name not in st.session_state.completed_nodes:
                    st.session_state.completed_nodes.append(node_name)
                label = NODE_LABELS.get(node_name, node_name)
                if label not in st.session_state.execution_logs or node_name in {
                    "fetch_jobs_node",
                    "broaden_search_node",
                }:
                    st.session_state.execution_logs.append(label)
                status_box.write(f"• {label}")

        snapshot = graph.get_state(config)
        st.session_state.graph_state = snapshot.values

        if snapshot.next and snapshot.tasks and snapshot.tasks[0].interrupts:
            st.session_state.interrupt_payload = snapshot.tasks[0].interrupts[0].value
            intr_type = (
                st.session_state.interrupt_payload.get("type")
                if isinstance(st.session_state.interrupt_payload, dict)
                else None
            )
            pause_label = (
                "Search plan ready — awaiting your approval"
                if intr_type == "plan_approval"
                else "Clarification required — awaiting your answers"
            )
            status_box.update(
                label=pause_label,
                state="running",
            )
        else:
            st.session_state.interrupt_payload = None
            st.session_state.phase = "results"
            _record_run_history(snapshot.values)
            status_box.update(label="Market intelligence report ready", state="complete")


def _render_sidebar() -> str:
    """Render the clean dark navy sidebar navigation matching the SaaS reference."""
    with st.sidebar:
        st.markdown(
            '<div class="tms-brand-wrap">'
            '<div class="tms-brand-logo">T</div>'
            '<div>'
            '<div class="tms-brand-title">TALENT MARKET SCOUT</div>'
            '<div class="tms-brand-sub">AI Talent Intelligence</div>'
            '</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        st.divider()

        if st.session_state.get("_pending_nav") in NAV_ITEMS:
            st.session_state.active_page = st.session_state.pop("_pending_nav")

        active = st.session_state.active_page
        for item in NAV_ITEMS:
            btn_type = "primary" if item == active else "secondary"
            if st.button(
                item,
                key=f"nav_btn_{item}",
                type=btn_type,
                use_container_width=True,
            ):
                st.session_state.active_page = item
                st.rerun()

        st.divider()
        settings = load_settings()
        llm_dot = "tms-dot-ok" if settings.is_llm_configured else "tms-dot-warn"
        llm_status = f"{settings.active_llm_provider.title()} Ready" if settings.is_llm_configured else "Missing Key"
        adzuna_dot = "tms-dot-ok" if settings.is_adzuna_configured else "tms-dot-warn"
        adzuna_status = "Ready" if settings.is_adzuna_configured else "Missing Key"
        tid_short = str(st.session_state.get("thread_id", ""))[-8:]
        is_paused = bool(st.session_state.get("interrupt_payload"))
        has_report = bool((st.session_state.get("graph_state") or {}).get("final_report"))
        run_state = "Paused (HITL)" if is_paused else ("Report Ready" if has_report else "Idle")

        st.markdown(
            f'<div class="tms-sidebar-status">'
            f'<div class="tms-status-row"><span><span class="{llm_dot}"></span>LLM</span><strong>{llm_status}</strong></div>'
            f'<div class="tms-status-row"><span><span class="{adzuna_dot}"></span>Adzuna API</span><strong>{adzuna_status}</strong></div>'
            f'<div class="tms-status-row"><span>Thread</span><code>{tid_short}</code></div>'
            f'<div class="tms-status-row"><span>State</span><strong>{run_state}</strong></div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="tms-sidebar-footer-min">Talent Market Scout • {APP_VERSION} • {PROJECT_LABEL}</div>',
            unsafe_allow_html=True,
        )

    return st.session_state.active_page


def main() -> None:
    """Main Streamlit application entrypoint."""
    st.set_page_config(
        page_title="TALENT MARKET SCOUT — Talent Intelligence Platform",
        page_icon="T",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(SAAS_CSS, unsafe_allow_html=True)
    _init_session_state()

    active_page = _render_sidebar()

    if active_page == "Overview":
        render_overview_page(_navigate_to)
    elif active_page == "New Market Analysis":
        render_new_analysis_page(_run_graph_stream, _reset_session, _navigate_to)
    elif active_page == "Salary Intelligence":
        render_salary_intelligence_page(_navigate_to)
    elif active_page == "Skill Intelligence":
        render_skill_intelligence_page(_navigate_to)
    elif active_page == "Hiring Demand":
        render_hiring_demand_page(_navigate_to)
    elif active_page == "Job Explorer":
        render_job_explorer_page(_navigate_to)
    elif active_page == "AI Insights & Recommendations":
        render_ai_insights_page(_navigate_to)
    elif active_page == "Reports & History":
        render_reports_history_page(_reset_session, _navigate_to)


if __name__ == "__main__":
    main()
