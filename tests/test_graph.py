"""End-to-end mocked tests for the LangGraph StateGraph, HITL interrupt/resume, and retries."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

from langchain_core.messages import AIMessage
from langgraph.types import Command

from agent.graph import build_graph, get_checkpointer, get_store, route_after_clarity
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


def _sample_jobs(count: int, prefix: str = "job") -> list[dict[str, Any]]:
    return [
        {
            "job_id": f"{prefix}-{i}",
            "has_api_id": True,
            "title": f"Senior Python Backend Engineer ({prefix}-{i})",
            "company": f"Company {prefix}-{i}",
            "location": "Austin, TX",
            "location_area": ["US", "Texas", "Austin"],
            "description": "Looking for Python, PostgreSQL, FastAPI, Docker, and AWS experience.",
            "salary_min": 140000.0 + (i * 500),
            "salary_max": 170000.0 + (i * 500),
            "salary_is_predicted": False,
            "currency": "USD",
            "posted_at": "2026-12-10T10:00:00Z",
            "job_url": f"https://example.com/{prefix}-{i}",
            "contract_type": "permanent",
            "country_code": "us",
        }
        for i in range(count)
    ]


def _sample_report(postings_analyzed: int, questions: list[str], answers: dict[str, str]) -> MarketReport:
    return MarketReport(
        summary="Strong demand for Senior Python Engineers in Austin with competitive compensation.",
        insights=[
            MarketInsight(
                finding="Python and PostgreSQL are the top required skills.",
                confidence="High" if postings_analyzed >= 15 else "Medium",
                supporting_posting_count=postings_analyzed,
            )
        ],
        recommendations=HiringRecommendations(
            suggested_job_title="Senior Python Backend Engineer",
            salary_band=SalaryBandRecommendation(
                currency="USD",
                min_annual=145000.0,
                max_annual=175000.0,
                note="Based on analyzed USD annual postings.",
            ),
            top_skills=["Python", "PostgreSQL", "AWS", "Docker"],
        ),
        hiring_outlook=HiringOutlook(
            rating="Competitive",
            reason="Healthy posting volume with strong competition for senior backend talent.",
        ),
        run_notes=RunNotes(
            questions_asked=questions,
            answers=answers,
            postings_analyzed=postings_analyzed,
            assumptions=[],
        ),
    )


def _make_mock_llm(
    clarification: ClarificationAssessment,
    search_plan: SearchPlan,
    report: MarketReport,
) -> MagicMock:
    """Create a mock ChatOpenAI instance handling with_structured_output and bind_tools."""
    mock_llm = MagicMock()

    def structured_side_effect(schema: Any) -> MagicMock:
        runner = MagicMock()
        if schema is ClarificationAssessment:
            runner.invoke.return_value = clarification
        elif schema is SearchPlan:
            runner.invoke.return_value = search_plan
        elif schema is MarketReport:
            runner.invoke.return_value = report
        return runner

    mock_llm.with_structured_output.side_effect = structured_side_effect

    tool_bound = MagicMock()
    tool_bound.invoke.return_value = AIMessage(
        content="",
        tool_calls=[
            {
                "name": "search_adzuna_jobs",
                "args": {
                    "role": search_plan.keywords,
                    "location": search_plan.location_query,
                    "country_code": search_plan.country_code,
                    "max_postings": search_plan.target_postings,
                },
                "id": "call_mock_1",
            }
        ],
    )
    mock_llm.bind_tools.return_value = tool_bound
    return mock_llm


def test_clear_request_skips_clarification_and_produces_report() -> None:
    """Tests 1 & 10: Clear request skips interrupt() and produces a complete report."""
    clarification = ClarificationAssessment(
        clarification_required=False,
        questions=[],
        reasoning="Role, location, and seniority are clear.",
    )
    plan = SearchPlan(
        country_code="us",
        keywords="Senior Python Engineer",
        title_variations=["Python Backend Engineer"],
        location_query="Austin, TX",
        target_postings=20,
    )
    report = _sample_report(20, [], {})
    mock_llm = _make_mock_llm(clarification, plan, report)

    tool_output = {
        "status": "ok",
        "country_code": "us",
        "total_api_count": 20,
        "pages_fetched": 1,
        "raw_count": 20,
        "deduped_count": 20,
        "filtered_count": 20,
        "jobs": _sample_jobs(20),
        "error": None,
    }

    graph = build_graph(get_checkpointer())
    config = {"configurable": {"thread_id": "thread-clear-1"}}
    initial_state = {
        "role": "Senior Python Engineer",
        "location": "Austin, TX",
        "experience": "Senior",
        "work_mode": "Hybrid",
        "currency": "USD",
    }

    with (
        patch("agent.nodes._get_llm", return_value=mock_llm),
        patch("agent.nodes.search_adzuna_jobs") as mock_tool,
    ):
        mock_tool.invoke.return_value = tool_output
        result = graph.invoke(initial_state, config=config)

    assert "__interrupt__" not in result
    assert result["clarification_required"] is False
    assert result["retry_count"] == 0
    assert result["final_report"] is not None
    assert "Talent Market Brief" in result["markdown_report"]


def test_ambiguous_request_pauses_and_resumes_preserving_state() -> None:
    """Tests 2, 3, 4, 5, 6: Ambiguous request triggers interrupt(), pauses, and resumes with Command."""
    questions = [
        "Which engineering specialization (e.g., Backend, Frontend, Data)?",
        "Which target city or country should we search?",
    ]
    clarification = ClarificationAssessment(
        clarification_required=True,
        questions=questions,
        reasoning="Role 'Engineer' and location 'Anywhere' are too broad.",
    )
    plan = SearchPlan(
        country_code="us",
        keywords="Backend Python Engineer",
        title_variations=["Python Developer"],
        location_query="New York, NY",
        target_postings=20,
    )
    answers = {
        questions[0]: "Backend Python",
        questions[1]: "New York, NY",
    }
    report = _sample_report(18, questions, answers)
    mock_llm = _make_mock_llm(clarification, plan, report)

    tool_output = {
        "status": "ok",
        "country_code": "us",
        "total_api_count": 18,
        "pages_fetched": 1,
        "raw_count": 18,
        "deduped_count": 18,
        "filtered_count": 18,
        "jobs": _sample_jobs(18),
        "error": None,
    }

    graph = build_graph(get_checkpointer())
    thread_id = "thread-ambiguous-42"
    config = {"configurable": {"thread_id": thread_id}}
    initial_state = {
        "role": "Engineer",
        "location": "Anywhere",
        "experience": "Senior",
        "work_mode": "Remote",
        "currency": "USD",
    }

    with (
        patch("agent.nodes._get_llm", return_value=mock_llm),
        patch("agent.nodes.search_adzuna_jobs") as mock_tool,
    ):
        mock_tool.invoke.return_value = tool_output

        # Step 1: Invoke -> should pause at clarification_node via interrupt()
        graph.invoke(initial_state, config=config)

        # Verify graph paused at clarification_node and checkpoint preserved previous state
        snapshot = graph.get_state(config)
        assert snapshot.next == ("clarification_node",)
        assert snapshot.tasks
        assert snapshot.tasks[0].interrupts
        interrupt_payload = snapshot.tasks[0].interrupts[0].value
        assert interrupt_payload["questions"] == questions
        assert snapshot.values["role"] == "Engineer"
        assert snapshot.values["currency"] == "USD"

        # Step 2: Resume with Command(resume=answers) using the SAME thread_id
        resumed_result = graph.invoke(Command(resume=answers), config=config)

    resumed_snapshot = graph.get_state(config)
    assert resumed_snapshot.next == ()
    assert resumed_result["role"] == "Engineer"
    assert resumed_result["currency"] == "USD"
    assert resumed_result["clarification_required"] is True
    assert resumed_result["clarification_answers"] == answers
    assert resumed_result["final_report"] is not None


def test_insufficient_postings_trigger_broadening_and_cap_at_two_retries() -> None:
    """Tests 7, 8, 9: Sparse postings broaden search up to max 2 retries and still analyze available data."""
    clarification = ClarificationAssessment(
        clarification_required=False,
        questions=[],
        reasoning="Clear request.",
    )
    plan = SearchPlan(
        country_code="us",
        keywords="Staff Quantum Python Engineer",
        title_variations=["Senior Python Engineer", "Python Engineer"],
        location_query="Austin, TX",
        target_postings=25,
    )
    report = _sample_report(6, [], {})
    mock_llm = _make_mock_llm(clarification, plan, report)

    # Initial search + 2 retries = 3 fetch calls total, returning 2 unique jobs each time (6 total < 15).
    responses = [
        {"status": "ok", "jobs": _sample_jobs(2, prefix="try0"), "error": None},
        {"status": "ok", "jobs": _sample_jobs(2, prefix="try1"), "error": None},
        {"status": "ok", "jobs": _sample_jobs(2, prefix="try2"), "error": None},
        {"status": "ok", "jobs": _sample_jobs(2, prefix="extra"), "error": None},
    ]

    graph = build_graph(get_checkpointer())
    config = {"configurable": {"thread_id": "thread-retry-cap"}}
    initial_state = {
        "role": "Staff Quantum Python Engineer",
        "location": "Austin, TX",
        "experience": "Staff",
        "work_mode": "Hybrid",
        "currency": "USD",
    }

    with (
        patch("agent.nodes._get_llm", return_value=mock_llm),
        patch("agent.nodes.search_adzuna_jobs") as mock_tool,
    ):
        mock_tool.invoke.side_effect = responses
        result = graph.invoke(initial_state, config=config)

    # Must have retried exactly 2 times (3 total fetches) and never exceeded 2.
    assert result["retry_count"] == 2
    assert mock_tool.invoke.call_count == 3
    assert len(result["job_postings"]) == 6
    assert result["final_report"] is not None
    assert any("Maximum search retries (2) reached" in note for note in result["run_notes"])


def test_missing_required_inputs_fail_gracefully_at_intake() -> None:
    """Verify missing role or location ends cleanly at intake without calling LLM/API."""
    graph = build_graph(get_checkpointer())
    config = {"configurable": {"thread_id": "thread-invalid"}}
    result = graph.invoke({"role": "", "location": ""}, config=config)

    assert len(result["error_messages"]) == 2
    assert result["final_report"] is None


def test_api_failure_with_zero_postings_does_not_generate_fake_success_report() -> None:
    """Verify Adzuna error + 0 postings aborts report synthesis instead of faking success."""
    clarification = ClarificationAssessment(
        clarification_required=False,
        questions=[],
        reasoning="Clear request.",
    )
    plan = SearchPlan(
        country_code="us",
        keywords="Python Engineer",
        location_query="Austin, TX",
        target_postings=20,
    )
    report = _sample_report(0, [], {})
    mock_llm = _make_mock_llm(clarification, plan, report)

    graph = build_graph(get_checkpointer())
    config = {"configurable": {"thread_id": "thread-api-error"}}

    with (
        patch("agent.nodes._get_llm", return_value=mock_llm),
        patch("agent.nodes.search_adzuna_jobs") as mock_tool,
    ):
        mock_tool.invoke.return_value = {
            "status": "error",
            "jobs": [],
            "error": "Adzuna API client error (HTTP 401): Unauthorized",
        }
        result = graph.invoke(
            {
                "role": "Python Engineer",
                "location": "Austin, TX",
                "experience": "Senior",
                "work_mode": "Remote",
                "currency": "USD",
            },
            config=config,
        )

    assert result["final_report"] is None
    assert "Execution Failed" in result["markdown_report"]
    assert any("401" in err for err in result["error_messages"])


def test_explicit_clarify_or_skip_routing_decisions() -> None:
    """Verify route_after_clarity cleanly routes between ask_user and skip."""
    assert route_after_clarity({"clarification_required": True, "clarification_questions": ["Which city?"]}) == "ask_user"
    assert route_after_clarity({"clarification_required": False, "clarification_questions": []}) == "skip"
    assert route_after_clarity({"clarification_required": True, "clarification_questions": []}) == "skip"


def test_parallel_send_skill_batching_over_200_postings() -> None:
    """Verify LangGraph Send fans out >200 postings across batches and reconciles without double counting."""
    clarification = ClarificationAssessment(
        clarification_required=False,
        questions=[],
        reasoning="Clear request.",
    )
    plan = SearchPlan(
        country_code="us",
        keywords="Senior Python Engineer",
        location_query="Austin, TX",
        target_postings=220,
    )
    report = _sample_report(220, [], {})
    mock_llm = _make_mock_llm(clarification, plan, report)

    graph = build_graph(get_checkpointer(), store=get_store())
    config = {"configurable": {"thread_id": "thread-send-220"}}
    with (
        patch("agent.nodes._get_llm", return_value=mock_llm),
        patch("agent.nodes.search_adzuna_jobs") as mock_tool,
    ):
        mock_tool.invoke.return_value = {"status": "ok", "jobs": _sample_jobs(220), "error": None}
        result = graph.invoke(
            {
                "role": "Senior Python Engineer",
                "location": "Austin, TX",
                "experience": "Senior",
                "work_mode": "Hybrid",
                "currency": "USD",
            },
            config=config,
        )

    skills_res = result["analysis_results"]["skills"]
    assert skills_res["total_postings_analyzed"] == 220
    assert skills_res["batches_processed"] == 5
    by_skill = {item["skill"]: item for item in skills_res["top_skills"]}
    assert by_skill["Python"]["posting_count"] == 220
    assert len(by_skill["Python"]["posting_ids"]) == 220


def test_langgraph_store_remembers_preferences_across_runs() -> None:
    """Verify LangGraph InMemoryStore persists currency & work_mode across separate thread_ids."""
    clarification = ClarificationAssessment(
        clarification_required=False,
        questions=[],
        reasoning="Clear request.",
    )
    plan = SearchPlan(
        country_code="in",
        keywords="Data Analyst",
        location_query="Bangalore",
        target_postings=20,
    )
    report = _sample_report(20, [], {})
    mock_llm = _make_mock_llm(clarification, plan, report)

    shared_store = get_store()
    graph = build_graph(get_checkpointer(), store=shared_store)

    with (
        patch("agent.nodes._get_llm", return_value=mock_llm),
        patch("agent.nodes.search_adzuna_jobs") as mock_tool,
    ):
        mock_tool.invoke.return_value = {"status": "ok", "jobs": _sample_jobs(20), "error": None}

        # Run 1: explicitly set INR + Hybrid
        graph.invoke(
            {
                "user_id": "recruiter-1",
                "role": "Data Analyst",
                "location": "Bangalore",
                "currency": "INR",
                "work_mode": "Hybrid",
            },
            config={"configurable": {"thread_id": "store-run-1"}},
        )

        # Run 2: omit currency & work_mode on a brand new thread_id
        run2 = graph.invoke(
            {
                "user_id": "recruiter-1",
                "role": "Data Engineer",
                "location": "Bangalore",
                "currency": "",
                "work_mode": "",
            },
            config={"configurable": {"thread_id": "store-run-2"}},
        )

    assert run2["currency"] == "INR"
    assert run2["work_mode"] == "Hybrid"
    assert any("LangGraph Store" in note for note in run2["run_notes"])


def test_vague_clarification_answer_and_structured_retry() -> None:
    """Verify vague user answers log assumptions and structured output retries on None."""
    questions = ["Which engineering discipline?"]
    clarification = ClarificationAssessment(
        clarification_required=True,
        questions=questions,
        reasoning="Generic role.",
    )
    plan = SearchPlan(
        country_code="us",
        keywords="Engineer",
        location_query="Austin, TX",
        target_postings=18,
    )
    report = _sample_report(18, questions, {questions[0]: "any"})

    mock_llm = MagicMock()

    def structured_side_effect(schema: Any) -> MagicMock:
        runner = MagicMock()
        if schema is ClarificationAssessment:
            runner.invoke.return_value = clarification
        elif schema is SearchPlan:
            # First return None (simulating malformed output), then succeed on repair retry!
            runner.invoke.side_effect = [None, plan]
        elif schema is MarketReport:
            runner.invoke.return_value = report
        return runner

    mock_llm.with_structured_output.side_effect = structured_side_effect
    tool_bound = MagicMock()
    tool_bound.invoke.return_value = AIMessage(
        content="",
        tool_calls=[{"name": "search_adzuna_jobs", "args": {"role": "Engineer", "country_code": "us"}, "id": "c1"}],
    )
    mock_llm.bind_tools.return_value = tool_bound

    graph = build_graph(get_checkpointer(), store=get_store())
    config = {"configurable": {"thread_id": "thread-vague-retry"}}

    with (
        patch("agent.nodes._get_llm", return_value=mock_llm),
        patch("agent.nodes.search_adzuna_jobs") as mock_tool,
    ):
        mock_tool.invoke.return_value = {"status": "ok", "jobs": _sample_jobs(18), "error": None}
        graph.invoke({"role": "Engineer", "location": "Austin, TX"}, config=config)
        resumed = graph.invoke(Command(resume={questions[0]: "any"}), config=config)

    assert resumed["final_report"] is not None
    assert any("non-specific answer" in note.lower() for note in resumed["run_notes"])


def test_optional_second_hitl_plan_approval_pause_and_edit() -> None:
    """Verify optional second HITL pause lets user edit search plan before fetching."""
    clarification = ClarificationAssessment(
        clarification_required=False,
        questions=[],
        reasoning="Clear request.",
    )
    plan = SearchPlan(
        country_code="us",
        keywords="Data Scientist",
        title_variations=["ML Scientist"],
        location_query="Austin, TX",
        target_postings=20,
    )
    report = _sample_report(20, [], {})
    mock_llm = _make_mock_llm(clarification, plan, report)

    graph = build_graph(get_checkpointer(), store=get_store())
    config = {"configurable": {"thread_id": "thread-plan-approval"}}

    with (
        patch("agent.nodes._get_llm", return_value=mock_llm),
        patch("agent.nodes.search_adzuna_jobs") as mock_tool,
    ):
        mock_tool.invoke.return_value = {"status": "ok", "jobs": _sample_jobs(20), "error": None}
        graph.invoke(
            {
                "role": "Data Scientist",
                "location": "Austin, TX",
                "require_plan_approval": True,
            },
            config=config,
        )

        snapshot = graph.get_state(config)
        assert snapshot.next == ("plan_approval_node",)
        payload = snapshot.tasks[0].interrupts[0].value
        assert payload["type"] == "plan_approval"
        assert payload["search_plan"]["keywords"] == "Data Scientist"

        resumed = graph.invoke(
            Command(
                resume={
                    "keywords": "Applied Scientist",
                    "location_query": "Seattle, WA",
                    "country_code": "us",
                    "target_postings": 25,
                }
            ),
            config=config,
        )

    assert resumed["search_plan"]["keywords"] == "Applied Scientist"
    assert resumed["search_plan"]["location_query"] == "Seattle, WA"
    assert resumed["resolved_role"] == "Applied Scientist"
    assert any("edited and approved" in note.lower() for note in resumed["run_notes"])
