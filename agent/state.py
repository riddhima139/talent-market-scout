"""Shared LangGraph state schema for Talent Market Scout AI."""

from __future__ import annotations

from typing import Annotated, Any, Optional, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


def _reduce_skill_batches(
    existing: Optional[list[dict[str, Any]]],
    incoming: Optional[list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Accumulate parallel Send skill-batch outputs, resetting when None is passed."""
    if incoming is None:
        return []
    return list(existing or []) + list(incoming)


class AgentState(TypedDict, total=False):
    """Shared state passed between LangGraph nodes during a scout run."""

    # User identity and hiring request inputs
    user_id: str
    role: str
    location: str
    experience: str
    work_mode: str
    currency: str
    additional_requirements: str
    require_plan_approval: bool

    # Human-in-the-loop clarification state
    clarification_required: bool
    clarification_reasoning: str
    clarification_questions: list[str]
    clarification_answers: dict[str, str]
    resolved_role: str
    resolved_location: str

    # Search planning and tool-calling loop state
    search_plan: dict[str, Any]
    messages: Annotated[list[AnyMessage], add_messages]
    job_postings: list[dict[str, Any]]
    retry_count: int
    enough_jobs: bool

    # Parallel batch skill extraction & market analysis outputs
    skill_batch_outputs: Annotated[list[dict[str, Any]], _reduce_skill_batches]
    analysis_results: dict[str, Any]
    final_report: Optional[dict[str, Any]]
    markdown_report: str

    # Diagnostics and run metadata
    error_messages: list[str]
    run_notes: list[str]
