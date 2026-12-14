"""LangGraph StateGraph construction, conditional routing, Send fan-out, and Store."""

from __future__ import annotations

from typing import Literal, Union

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore
from langgraph.types import Send

from agent.nodes import (
    analysis_node,
    assess_clarity_node,
    broaden_search_node,
    check_postings_node,
    clarification_node,
    extract_skill_batch_node,
    fetch_jobs_node,
    intake_node,
    plan_approval_node,
    prepare_analysis_node,
    report_node,
    search_planning_node,
)
from agent.state import AgentState
from config import get_logger, load_settings

logger = get_logger(__name__)

SKILL_BATCH_SIZE = 50


def get_checkpointer() -> MemorySaver:
    """Create and return an in-memory checkpointer for HITL pause/resume."""
    return MemorySaver()


def get_store() -> InMemoryStore:
    """Create and return an in-memory LangGraph Store for cross-run user preferences."""
    return InMemoryStore()


def route_after_intake(state: AgentState) -> Literal["assess", "invalid"]:
    """Route to clarity assessment if required inputs are valid, otherwise end early."""
    if state.get("error_messages"):
        logger.warning("Routing to END after intake validation errors.")
        return "invalid"
    return "assess"


def route_after_clarity(state: AgentState) -> Literal["ask_user", "skip"]:
    """Explicit graph routing decision: pause for user clarification or skip straight to planning."""
    if state.get("clarification_required") and state.get("clarification_questions"):
        logger.info("Routing to clarification_node for HITL pause.")
        return "ask_user"
    logger.info("Request clear; skipping clarification_node -> search_planning_node.")
    return "skip"


def route_after_planning(state: AgentState) -> Literal["approve", "fetch"]:
    """Route to optional search-plan approval pause if requested, otherwise fetch immediately."""
    if state.get("require_plan_approval"):
        logger.info("Routing to plan_approval_node for optional HITL search-plan review.")
        return "approve"
    return "fetch"


def route_after_check_postings(state: AgentState) -> Literal["analyze", "broaden"]:
    """Decide whether to analyze collected postings or broaden the search (max 2 retries)."""
    settings = load_settings()
    enough = bool(state.get("enough_jobs", False))
    retry_count = int(state.get("retry_count", 0))
    postings = state.get("job_postings") or []
    errors = state.get("error_messages") or []

    # Do not waste retries if an upstream API/auth error prevented fetching any postings.
    if errors and len(postings) == 0:
        logger.warning("Upstream fetch error with 0 postings; skipping retries and routing to analysis/report.")
        return "analyze"

    if enough:
        logger.info("Sufficient postings collected (%d); routing to analysis.", len(postings))
        return "analyze"

    if retry_count < settings.max_search_retries:
        logger.info(
            "Insufficient postings (%d < %d) and retry_count=%d < %d; routing to broaden_search_node.",
            len(postings),
            settings.min_job_postings,
            retry_count,
            settings.max_search_retries,
        )
        return "broaden"

    logger.info(
        "Retry limit reached (retry_count=%d); proceeding to analysis with %d postings.",
        retry_count,
        len(postings),
    )
    return "analyze"


def fan_out_skill_batches(state: AgentState) -> Union[list[Send], Literal["analysis_node"]]:
    """Fan out skill extraction across posting batches in parallel using LangGraph Send."""
    postings = state.get("job_postings") or []
    unique_postings: list[dict] = []
    seen_ids: set[str] = set()
    for idx, job in enumerate(postings):
        jid = str(job.get("job_id") or f"idx-{idx}")
        if jid in seen_ids:
            continue
        seen_ids.add(jid)
        unique_postings.append({**job, "job_id": jid})

    if not unique_postings:
        return "analysis_node"

    sends: list[Send] = []
    for batch_idx, start in enumerate(range(0, len(unique_postings), SKILL_BATCH_SIZE)):
        batch = unique_postings[start : start + SKILL_BATCH_SIZE]
        sends.append(
            Send(
                "extract_skill_batch_node",
                {"batch": batch, "batch_index": batch_idx},
            )
        )
    logger.info("Fanning out %d posting(s) across %d parallel Send skill batch(es).", len(unique_postings), len(sends))
    return sends


def build_graph(
    checkpointer: MemorySaver | None = None,
    store: BaseStore | None = None,
):
    """Build and compile the Talent Market Scout StateGraph with checkpointer and Store."""
    builder = StateGraph(AgentState)

    # Register all workflow nodes
    builder.add_node("intake_node", intake_node)
    builder.add_node("assess_clarity_node", assess_clarity_node)
    builder.add_node("clarification_node", clarification_node)
    builder.add_node("search_planning_node", search_planning_node)
    builder.add_node("plan_approval_node", plan_approval_node)
    builder.add_node("fetch_jobs_node", fetch_jobs_node)
    builder.add_node("check_postings_node", check_postings_node)
    builder.add_node("broaden_search_node", broaden_search_node)
    builder.add_node("prepare_analysis_node", prepare_analysis_node)
    builder.add_node("extract_skill_batch_node", extract_skill_batch_node)
    builder.add_node("analysis_node", analysis_node)
    builder.add_node("report_node", report_node)

    # Wire edges and explicit conditional routing decisions
    builder.add_edge(START, "intake_node")
    builder.add_conditional_edges(
        "intake_node",
        route_after_intake,
        {
            "assess": "assess_clarity_node",
            "invalid": END,
        },
    )
    builder.add_conditional_edges(
        "assess_clarity_node",
        route_after_clarity,
        {
            "ask_user": "clarification_node",
            "skip": "search_planning_node",
        },
    )
    builder.add_edge("clarification_node", "search_planning_node")
    builder.add_conditional_edges(
        "search_planning_node",
        route_after_planning,
        {
            "approve": "plan_approval_node",
            "fetch": "fetch_jobs_node",
        },
    )
    builder.add_edge("plan_approval_node", "fetch_jobs_node")
    builder.add_edge("fetch_jobs_node", "check_postings_node")
    builder.add_conditional_edges(
        "check_postings_node",
        route_after_check_postings,
        {
            "analyze": "prepare_analysis_node",
            "broaden": "broaden_search_node",
        },
    )
    builder.add_edge("broaden_search_node", "fetch_jobs_node")
    builder.add_conditional_edges(
        "prepare_analysis_node",
        fan_out_skill_batches,
        ["extract_skill_batch_node", "analysis_node"],
    )
    builder.add_edge("extract_skill_batch_node", "analysis_node")
    builder.add_edge("analysis_node", "report_node")
    builder.add_edge("report_node", END)

    memory = checkpointer or get_checkpointer()
    long_term_store = store or get_store()
    return builder.compile(checkpointer=memory, store=long_term_store)
