"""QA end-to-end tests covering API failures, edge-case analysis, report validation, and Streamlit UI."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import requests
import streamlit as st
from langgraph.types import Command

from agent.graph import build_graph, get_checkpointer
from agent.schemas import (
    ClarificationAssessment,
    HiringOutlook,
    HiringRecommendations,
    MarketInsight,
    MarketReport,
    RunNotes,
    SalaryBandRecommendation,
    SearchPlan,
)
from config import Settings
from services.report_generator import (
    build_fallback_report,
    enforce_insight_confidence,
    render_markdown_report,
)
from services.salary_analysis import analyze_demand, analyze_salaries
from services.skills_analysis import analyze_skills
from tools.jobs_api import AdzunaClient


def _test_settings() -> Settings:
    return Settings(
        adzuna_app_id="test-id",
        adzuna_app_key="test-key",
        api_timeout_seconds=5,
    )


def _mock_resp(status_code: int, payload: dict | None = None, text: str = "", bad_json: bool = False) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    if bad_json:
        resp.json.side_effect = ValueError("Invalid JSON")
    elif payload is not None:
        resp.json.return_value = payload
    return resp


# --- Section 4: API Failure Tests ---


def test_api_timeout_retries_and_returns_structured_error() -> None:
    """Verify requests.Timeout retries up to max_retries and returns status='error' without crashing."""
    session = MagicMock(spec=requests.Session)
    session.get.side_effect = requests.Timeout("Read timed out")

    with patch("tools.jobs_api.time.sleep", return_value=None):
        client = AdzunaClient(settings=_test_settings(), session=session, max_retries=2, backoff_seconds=0.1)
        res = client.search_jobs(role="Data Analyst", location="Bangalore", country_code="in")

    assert res["status"] == "error"
    assert res["jobs"] == []
    assert session.get.call_count == 3
    assert "failed after 3 attempts" in res["error"]


def test_api_http_500_retries_and_returns_structured_error() -> None:
    """Verify HTTP 500 server errors retry and return structured error cleanly."""
    session = MagicMock(spec=requests.Session)
    session.get.return_value = _mock_resp(500, text="Internal Server Error")

    with patch("tools.jobs_api.time.sleep", return_value=None):
        client = AdzunaClient(settings=_test_settings(), session=session, max_retries=2, backoff_seconds=0.1)
        res = client.search_jobs(role="Data Analyst", location="Bangalore", country_code="in")

    assert res["status"] == "error"
    assert session.get.call_count == 3
    assert "500" in res["error"]


def test_api_invalid_json_returns_structured_error() -> None:
    """Verify HTTP 200 with malformed JSON returns status='error' without crashing."""
    session = MagicMock(spec=requests.Session)
    session.get.return_value = _mock_resp(200, bad_json=True)

    client = AdzunaClient(settings=_test_settings(), session=session, max_retries=0)
    res = client.search_jobs(role="Data Analyst", location="Bangalore", country_code="in")

    assert res["status"] == "error"
    assert "invalid json" in res["error"].lower()


# --- Section 5: Data Analysis Edge Cases ---


def test_currency_mismatch_and_empty_descriptions() -> None:
    """Verify currency mismatch never invents FX rates and empty descriptions do not crash."""
    postings = [
        {
            "job_id": "1",
            "title": "Data Analyst",
            "company": "Acme",
            "description": "",
            "salary_min": 100000,
            "salary_max": 120000,
            "currency": "USD",
        },
        {
            "job_id": "2",
            "title": "BI Analyst",
            "company": "Beta",
            "description": None,
            "salary_min": 80000,
            "salary_max": 90000,
            "currency": "USD",
        },
        {
            "job_id": "3",
            "title": "Analyst",
            "company": "Gamma",
            "description": "",
            "salary_min": 500000,
            "salary_max": 600000,
            "currency": "INR",
        },
    ]
    # Preferred currency EUR is absent -> falls back to most common native currency (USD) and excludes INR
    sal = analyze_salaries(postings, preferred_currency="EUR")
    assert sal["currency"] == "USD"
    assert sal["postings_with_salary"] == 2
    assert any("without inventing exchange rates" in a for a in sal["assumptions"])

    skills = analyze_skills(postings)
    assert skills["total_postings_analyzed"] == 3
    assert skills["top_skills"] == []


# --- Section 6: Report Validation ---


def test_report_validation_json_markdown_and_source_consistency() -> None:
    """Verify generated JSON & Markdown are valid and statistics match source data."""
    postings = [
        {
            "job_id": f"j-{i}",
            "title": "Data Analyst",
            "company": f"Comp {i % 3}",
            "description": "SQL and Python required.",
            "salary_min": 80000.0,
            "salary_max": 100000.0,
            "currency": "USD",
            "posted_at": "2026-12-10T00:00:00Z",
        }
        for i in range(12)
    ]
    demand = analyze_demand(postings)
    salary = analyze_salaries(postings, preferred_currency="USD")
    skills = analyze_skills(postings)

    report = build_fallback_report(
        role="Data Analyst",
        location="Austin, TX",
        analysis_results={"demand": demand, "salary": salary, "skills": skills},
        questions_asked=["What seniority?"],
        answers={"What seniority?": "Mid-level"},
        assumptions=salary["assumptions"],
    )
    report = enforce_insight_confidence(report, total_postings=len(postings))

    # JSON round-trip
    json_str = report.model_dump_json()
    parsed = json.loads(json_str)
    assert parsed["hiring_outlook"]["rating"] in {"Favourable", "Competitive", "Hard to fill"}
    assert parsed["run_notes"]["postings_analyzed"] == 12
    for ins in parsed["insights"]:
        assert ins["confidence"] in {"High", "Medium", "Low"}
        assert 0 <= ins["supporting_posting_count"] <= 12

    # Markdown readability
    md = render_markdown_report(report)
    assert "# Talent Market Brief" in md
    assert "## Hiring Outlook" in md
    assert "90,000" in md


# --- Section 7: Streamlit Frontend Tests ---


def test_streamlit_form_validation_and_hitl_resume_and_reset() -> None:
    """Verify Streamlit UI validates input, handles interrupt()/resume, renders charts, and resets thread_id."""
    questions = ["Which engineering discipline?", "Which city in Texas?"]
    clarification = ClarificationAssessment(
        clarification_required=True,
        questions=questions,
        reasoning="Role and location are broad.",
    )
    plan = SearchPlan(
        country_code="us",
        keywords="Software Engineer",
        title_variations=["Backend Engineer"],
        location_query="Austin, TX",
        target_postings=20,
    )
    jobs = [
        {
            "job_id": f"ui-{i}",
            "has_api_id": True,
            "title": f"Software Engineer {i}",
            "company": f"TechCo {i}",
            "location": "Austin, TX",
            "location_area": ["US", "Texas", "Austin"],
            "description": "Python, SQL, Docker, AWS.",
            "salary_min": 130000.0,
            "salary_max": 160000.0,
            "salary_is_predicted": False,
            "currency": "USD",
            "posted_at": "2026-12-10T00:00:00Z",
            "job_url": f"https://example.com/{i}",
            "contract_type": "permanent",
            "country_code": "us",
        }
        for i in range(16)
    ]
    report = MarketReport(
        summary="Strong demand for Software Engineers in Austin.",
        insights=[
            MarketInsight(
                finding="Python and SQL are top skills.",
                confidence="Medium",
                supporting_posting_count=16,
                evidence="16 of 16 postings.",
            )
        ],
        recommendations=HiringRecommendations(
            suggested_job_title="Software Engineer",
            salary_band=SalaryBandRecommendation(
                currency="USD",
                min_annual=130000.0,
                max_annual=160000.0,
                note="Observed range.",
            ),
            top_skills=["Python", "SQL", "Docker", "AWS"],
        ),
        hiring_outlook=HiringOutlook(rating="Competitive", reason="Active hiring."),
        run_notes=RunNotes(questions_asked=questions, answers={}, postings_analyzed=16, assumptions=[]),
    )

    mock_llm = MagicMock()
    from langchain_core.messages import AIMessage

    def structured_side_effect(schema):
        runner = MagicMock()
        if schema is ClarificationAssessment:
            runner.invoke.return_value = clarification
        elif schema is SearchPlan:
            runner.invoke.return_value = plan
        elif schema is MarketReport:
            runner.invoke.return_value = report
        return runner

    mock_llm.with_structured_output.side_effect = structured_side_effect
    tool_bound = MagicMock()
    tool_bound.invoke.return_value = AIMessage(
        content="",
        tool_calls=[{"name": "search_adzuna_jobs", "args": {"role": "Software Engineer", "country_code": "us"}, "id": "c1"}],
    )
    mock_llm.bind_tools.return_value = tool_bound

    with (
        patch("agent.nodes._get_llm", return_value=mock_llm),
        patch("agent.nodes.search_adzuna_jobs") as mock_tool,
    ):
        mock_tool.invoke.return_value = {"status": "ok", "jobs": jobs, "error": None}

        import app

        # Reset session state cleanly
        st.session_state.clear()
        app._init_session_state()
        initial_thread_id = st.session_state.thread_id
        assert st.session_state.phase == "request"

        # 1. Ambiguous request -> pauses at interrupt() on initial_thread_id
        initial_input = {
            "role": "Engineer",
            "location": "Texas",
            "experience": "Mid-level",
            "work_mode": "Any",
            "currency": "USD",
        }
        with patch.object(st, "status") as mock_status:
            mock_status.return_value.__enter__.return_value = MagicMock()
            app._run_graph_stream(initial_input)

        assert st.session_state.interrupt_payload is not None
        assert st.session_state.interrupt_payload["questions"] == questions
        assert st.session_state.thread_id == initial_thread_id

        # 2. Resume with Command(resume=...) on the SAME thread_id -> completes
        answers = {questions[0]: "Software Engineer", questions[1]: "Austin, TX"}
        with patch.object(st, "status") as mock_status:
            mock_status.return_value.__enter__.return_value = MagicMock()
            app._run_graph_stream(Command(resume=answers))

        assert st.session_state.interrupt_payload is None
        assert st.session_state.phase == "results"
        assert st.session_state.thread_id == initial_thread_id
        assert st.session_state.graph_state["final_report"] is not None

        # 3. Verify Plotly charts render cleanly with data and empty states
        with patch.object(st, "plotly_chart") as mock_plotly:
            app._render_skills_chart(st.session_state.graph_state["analysis_results"]["skills"]["top_skills"])
            app._render_salary_chart(st.session_state.graph_state["analysis_results"]["salary"])
            assert mock_plotly.call_count == 2

        # 4. Start New Analysis resets state & generates a NEW thread_id
        app._reset_session()
        assert st.session_state.phase == "request"
        assert st.session_state.graph_state is None
        assert st.session_state.thread_id != initial_thread_id
