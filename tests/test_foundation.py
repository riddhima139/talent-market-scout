"""Foundation unit tests for Phase 1 setup, state, and Pydantic schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from agent.graph import get_checkpointer
from agent.schemas import (
    HiringOutlook,
    HiringRecommendations,
    MarketInsight,
    MarketReport,
    RunNotes,
    SalaryBandRecommendation,
)
from agent.state import AgentState
from config import load_settings, setup_logging


def test_settings_and_logging_load_cleanly() -> None:
    """Verify settings and logging initialize without requiring live API keys."""
    setup_logging("INFO")
    settings = load_settings()
    assert settings.openai_model
    assert settings.min_job_postings == 15
    assert settings.max_search_retries == 2


def test_agent_state_has_required_fields() -> None:
    """Verify AgentState TypedDict defines all required Phase 1 keys."""
    expected_keys = {
        "role",
        "location",
        "experience",
        "work_mode",
        "currency",
        "clarification_required",
        "clarification_questions",
        "clarification_answers",
        "search_plan",
        "job_postings",
        "retry_count",
        "enough_jobs",
        "analysis_results",
        "final_report",
        "markdown_report",
        "error_messages",
        "run_notes",
        "messages",
    }
    assert expected_keys.issubset(set(AgentState.__annotations__.keys()))


def test_memory_saver_checkpointer_instantiates() -> None:
    """Verify LangGraph MemorySaver checkpointer can be instantiated."""
    checkpointer = get_checkpointer()
    assert checkpointer is not None


def test_market_report_schema_validation() -> None:
    """Verify MarketReport accepts valid structured data."""
    report = MarketReport(
        summary="Demand for Senior Python Engineers in Austin is steady across fintech and SaaS.",
        insights=[
            MarketInsight(
                finding="Python and PostgreSQL appear in over half of analyzed postings.",
                confidence="High",
                supporting_posting_count=18,
            )
        ],
        recommendations=HiringRecommendations(
            suggested_job_title="Senior Python Backend Engineer",
            salary_band=SalaryBandRecommendation(
                currency="USD",
                min_annual=145000.0,
                max_annual=180000.0,
                note="Based on 12 postings disclosing annual USD compensation.",
            ),
            top_skills=["Python", "PostgreSQL", "AWS"],
        ),
        hiring_outlook=HiringOutlook(
            rating="Competitive",
            reason="Strong demand across mid-size tech firms with moderate salary transparency.",
        ),
        run_notes=RunNotes(
            questions_asked=[],
            answers={},
            postings_analyzed=25,
            assumptions=["Restricted salary stats to USD annual postings."],
        ),
    )
    assert report.hiring_outlook.rating == "Competitive"
    assert report.run_notes.postings_analyzed == 25


def test_market_report_rejects_invalid_literals() -> None:
    """Verify Pydantic rejects invalid confidence or hiring_outlook labels."""
    with pytest.raises(ValidationError):
        MarketInsight(
            finding="Invalid confidence test",
            confidence="Very High",  # type: ignore[arg-type]
            supporting_posting_count=5,
        )

    with pytest.raises(ValidationError):
        HiringOutlook(
            rating="Impossible",  # type: ignore[arg-type]
            reason="Invalid rating test",
        )


def test_salary_band_normalizes_inverted_bounds_and_currency() -> None:
    """Verify SalaryBandRecommendation swaps inverted bounds and uppercases currency."""
    band = SalaryBandRecommendation(
        currency="usd",
        min_annual=180000.0,
        max_annual=140000.0,
        note="Swapped test",
    )
    assert band.currency == "USD"
    assert band.min_annual == 140000.0
    assert band.max_annual == 180000.0
