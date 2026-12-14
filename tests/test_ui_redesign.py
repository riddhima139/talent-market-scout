"""Tests for the redesigned 8-page SaaS UI, charts, helpers, and HITL navigation safety."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import plotly.graph_objects as go
import streamlit as st

import app
from ui.charts import (
    build_employers_chart,
    build_location_chart,
    build_recency_chart,
    build_salary_band_chart,
    build_salary_histogram,
    build_skill_category_chart,
    build_skill_combinations_chart,
    build_skills_bar_chart,
)
from ui.helpers import (
    classify_skill_category,
    compute_location_distribution,
    compute_skill_combinations,
    enrich_postings_with_skills,
    extract_posting_salary_midpoints,
    format_salary_display,
)
from ui.pages.ai_insights import render_ai_insights_page
from ui.pages.hiring_demand import render_hiring_demand_page
from ui.pages.job_explorer import render_job_explorer_page
from ui.pages.overview import render_overview_page
from ui.pages.reports_history import render_reports_history_page
from ui.pages.salary_intel import render_salary_intelligence_page
from ui.pages.skill_intel import render_skill_intelligence_page


def _sample_graph_state() -> dict:
    sample_report_path = Path(__file__).resolve().parent.parent / "samples" / "test_a_clear_report.json"
    if sample_report_path.exists():
        report = json.loads(sample_report_path.read_text(encoding="utf-8"))
    else:
        report = {
            "summary": "Market summary.",
            "insights": [
                {
                    "finding": "Python is required.",
                    "confidence": "Medium",
                    "supporting_posting_count": 10,
                    "evidence": "10 postings",
                }
            ],
            "recommendations": {
                "suggested_job_title": "Data Analyst",
                "salary_band": {"currency": "INR", "min_annual": 600000, "max_annual": 1200000, "note": "Observed"},
                "top_skills": ["SQL", "Python"],
            },
            "hiring_outlook": {"rating": "Competitive", "reason": "Balanced demand."},
            "run_notes": {"questions_asked": [], "answers": {}, "postings_analyzed": 10, "assumptions": []},
        }

    postings = [
        {
            "job_id": f"ui-test-{i}",
            "title": "Data Analyst",
            "company": f"Analytics Corp {i % 3}",
            "location": "Bangalore, India",
            "description": "Need SQL, Python, Tableau, and Communication skills.",
            "salary_min": 600000.0 + i * 50000 if i < 6 else None,
            "salary_max": 900000.0 + i * 50000 if i < 6 else None,
            "salary_is_predicted": False,
            "currency": "INR" if i < 6 else None,
            "posted_at": "2026-12-10T10:00:00Z",
            "job_url": f"https://example.com/job/{i}",
        }
        for i in range(10)
    ]

    return {
        "role": "Data Analyst",
        "location": "Bangalore",
        "experience": "2-4 years",
        "work_mode": "Hybrid",
        "currency": "INR",
        "retry_count": 0,
        "job_postings": postings,
        "analysis_results": {
            "demand": {
                "total_postings": 10,
                "recency": {"last_7_days": 10, "last_30_days": 0, "older_than_30_days": 0, "unknown_date": 0},
                "top_employers": [{"employer": "Analytics Corp 0", "posting_count": 4}],
                "demand_observations": ["10 unique postings analyzed."],
            },
            "salary": {
                "currency": "INR",
                "postings_with_salary": 6,
                "disclosed_percentage": 60.0,
                "min_annual": 600000.0,
                "max_annual": 1150000.0,
                "median_annual": 875000.0,
                "p25_annual": 812500.0,
                "p75_annual": 937500.0,
                "assumptions": ["Annualized INR postings."],
            },
            "skills": {
                "total_postings_analyzed": 10,
                "batches_processed": 1,
                "top_skills": [
                    {"skill": "SQL", "posting_count": 10, "percentage": 100.0, "posting_ids": [f"ui-test-{i}" for i in range(10)]},
                    {"skill": "Python", "posting_count": 10, "percentage": 100.0, "posting_ids": [f"ui-test-{i}" for i in range(10)]},
                    {"skill": "Communication", "posting_count": 10, "percentage": 100.0, "posting_ids": [f"ui-test-{i}" for i in range(10)]},
                ],
            },
        },
        "final_report": report,
        "markdown_report": "# Talent Market Brief\n\nTest brief.",
        "error_messages": [],
    }


def test_ui_helpers_formatting_and_classification() -> None:
    """Verify UI helpers format missing salaries cleanly and classify skills accurately."""
    assert classify_skill_category("Python") == "Technical"
    assert classify_skill_category("Communication") == "Non-Technical"

    assert format_salary_display({"salary_min": None, "salary_max": None}) == "Not disclosed"
    assert format_salary_display({"salary_min": 0, "salary_max": 0, "currency": "USD"}) == "Not disclosed"
    assert "USD 120,000 – 150,000" in format_salary_display(
        {"salary_min": 120000, "salary_max": 150000, "currency": "USD", "salary_is_predicted": False}
    )

    top_skills = [
        {"skill": "SQL", "posting_ids": ["1", "2", "3"]},
        {"skill": "Python", "posting_ids": ["1", "2"]},
    ]
    combos = compute_skill_combinations(top_skills)
    assert combos == [{"combination": "SQL + Python", "posting_count": 2}]

    enriched = enrich_postings_with_skills([{"job_id": "1", "title": "Analyst", "description": "SQL and Python"}])
    assert enriched[0]["_skills"] == ["Python", "SQL"]


def test_all_plotly_chart_builders_return_figures_or_none_on_empty() -> None:
    """Verify every Plotly chart builder returns a Figure on real data and None on empty data."""
    state = _sample_graph_state()
    postings = state["job_postings"]
    analysis = state["analysis_results"]
    curr = analysis["salary"]["currency"]

    mids = extract_posting_salary_midpoints(postings, currency_filter=curr)
    assert isinstance(build_salary_histogram(mids, curr), go.Figure)
    assert build_salary_histogram([], curr) is None

    assert isinstance(build_salary_band_chart(analysis["salary"]), go.Figure)
    assert build_salary_band_chart({"currency": None, "postings_with_salary": 0}) is None

    assert isinstance(build_skills_bar_chart(analysis["skills"]["top_skills"]), go.Figure)
    assert build_skills_bar_chart([]) is None

    assert isinstance(build_skill_category_chart({"Technical": 20, "Non-Technical": 10}), go.Figure)
    assert build_skill_category_chart({"Technical": 0, "Non-Technical": 0}) is None

    combos = compute_skill_combinations(analysis["skills"]["top_skills"])
    assert isinstance(build_skill_combinations_chart(combos), go.Figure)
    assert build_skill_combinations_chart([]) is None

    assert isinstance(build_recency_chart(analysis["demand"]["recency"]), go.Figure)
    assert build_recency_chart({}) is None

    assert isinstance(build_employers_chart(analysis["demand"]["top_employers"]), go.Figure)
    assert build_employers_chart([]) is None

    locs = compute_location_distribution(postings)
    assert isinstance(build_location_chart(locs), go.Figure)
    assert build_location_chart([]) is None


def test_navigation_preserves_interrupted_graph_state() -> None:
    """Verify switching pages never resets thread_id or an active interrupt()."""
    st.session_state.clear()
    app._init_session_state()
    tid = st.session_state.thread_id
    st.session_state.interrupt_payload = {"questions": ["Which city?"], "reasoning": "Broad"}

    app._navigate_to("Salary Intelligence")
    assert st.session_state.active_page == "Salary Intelligence"
    assert st.session_state.thread_id == tid
    assert st.session_state.interrupt_payload == {"questions": ["Which city?"], "reasoning": "Broad"}


def test_record_run_history_prevents_duplicates() -> None:
    """Verify run history records completed runs once per thread_id."""
    st.session_state.clear()
    app._init_session_state()
    state = _sample_graph_state()

    app._record_run_history(state)
    app._record_run_history(state)
    assert len(st.session_state.run_history) == 1
    assert st.session_state.run_history[0]["role"] == "Data Analyst"


def test_all_pages_render_cleanly_in_empty_and_populated_states() -> None:
    """Verify all data pages render without errors when empty and when populated."""
    st.session_state.clear()
    app._init_session_state()

    noop_nav = MagicMock()
    noop_reset = MagicMock()

    # 1. Empty state check across all pages
    with (
        patch.object(st, "markdown"),
        patch.object(st, "button", return_value=False),
        patch.object(st, "info"),
        patch.object(st, "divider"),
    ):
        render_overview_page(noop_nav)
        render_salary_intelligence_page(noop_nav)
        render_skill_intelligence_page(noop_nav)
        render_hiring_demand_page(noop_nav)
        render_job_explorer_page(noop_nav)
        render_ai_insights_page(noop_nav)
        render_reports_history_page(noop_reset, noop_nav)

    # 2. Populated state check across all pages
    st.session_state.graph_state = _sample_graph_state()
    st.session_state.last_updated = "2026-12-14 15:50"
    app._record_run_history(st.session_state.graph_state)

    with (
        patch.object(st, "markdown"),
        patch.object(st, "button", return_value=False),
        patch.object(st, "download_button", return_value=False),
        patch.object(st, "link_button"),
        patch.object(st, "plotly_chart"),
        patch.object(st, "dataframe"),
        patch.object(st, "json"),
        patch.object(st, "info"),
        patch.object(st, "caption"),
        patch.object(st, "write"),
        patch.object(st, "divider"),
        patch.object(st, "text_input", return_value=""),
        patch.object(
            st,
            "selectbox",
            side_effect=lambda label, options, **kwargs: options[kwargs.get("index", 0)],
        ),
        patch.object(st, "checkbox", return_value=False),
        patch.object(st, "radio", return_value="All"),
        patch.object(st, "number_input", return_value=1),
    ):
        render_overview_page(noop_nav)
        render_salary_intelligence_page(noop_nav)
        render_skill_intelligence_page(noop_nav)
        render_hiring_demand_page(noop_nav)
        render_job_explorer_page(noop_nav)
        render_ai_insights_page(noop_nav)
        render_reports_history_page(noop_reset, noop_nav)
