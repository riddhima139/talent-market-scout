"""LangGraph node implementations for Talent Market Scout AI."""

from __future__ import annotations

import json
from typing import Any, Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
from langgraph.store.base import BaseStore
from langgraph.types import interrupt

from agent.prompts import (
    BROADEN_SEARCH_SYSTEM_PROMPT,
    CLARIFICATION_SYSTEM_PROMPT,
    FETCH_AGENT_SYSTEM_PROMPT,
    REPORT_SYSTEM_PROMPT,
    SEARCH_PLANNING_SYSTEM_PROMPT,
)
from agent.schemas import ClarificationAssessment, MarketReport, SearchPlan
from agent.state import AgentState
from config import get_logger, load_settings
from services.report_generator import (
    build_fallback_report,
    ground_report_to_analysis,
    render_markdown_report,
)
from services.salary_analysis import analyze_demand, analyze_salaries
from services.skills_analysis import (
    analyze_skills,
    extract_skill_batch,
    merge_skill_batches,
)
from tools.jobs_api import SUPPORTED_COUNTRIES, deduplicate_jobs, search_adzuna_jobs

logger = get_logger(__name__)

_VAGUE_ANSWERS = {
    "any",
    "anything",
    "either",
    "idk",
    "i don't know",
    "dont know",
    "not sure",
    "no preference",
    "n/a",
    "na",
    "none",
    "whatever",
    "not specified",
}

_PREF_NAMESPACE_PREFIX = "user_preferences"


def _get_llm(temperature: float = 0.0, provider_override: Optional[str] = None) -> BaseChatModel:
    """Instantiate the configured chat model (Google Gemini or OpenAI)."""
    settings = load_settings()
    provider = (provider_override or settings.active_llm_provider).lower()

    if provider == "gemini":
        if not settings.is_gemini_configured:
            raise ValueError("GEMINI_API_KEY (or GOOGLE_API_KEY) is not configured in .env.")
        return ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            google_api_key=settings.gemini_api_key,
            temperature=temperature,
            timeout=settings.api_timeout_seconds,
            max_retries=2,
        )

    if not settings.is_openai_configured:
        raise ValueError("OPENAI_API_KEY is not configured in .env.")
    return ChatOpenAI(
        model=settings.openai_model,
        api_key=settings.openai_api_key,
        temperature=temperature,
        timeout=settings.api_timeout_seconds,
        max_retries=2,
    )


def _invoke_structured_with_retry(
    schema: Any,
    messages: list[Any],
    temperature: float = 0.0,
) -> Any:
    """Invoke structured output with a repair retry and optional alternate-provider fallback."""
    settings = load_settings()
    primary = settings.active_llm_provider
    providers = [primary]
    alternate = "openai" if primary == "gemini" else "gemini"
    alternate_ready = (
        settings.is_openai_configured if alternate == "openai" else settings.is_gemini_configured
    )

    last_exc: Optional[Exception] = None
    for idx, provider in enumerate(providers + ([alternate] if alternate_ready else [])):
        try:
            llm = _get_llm(temperature=temperature) if idx == 0 else _get_llm(
                temperature=temperature, provider_override=provider
            )
        except Exception as exc:
            last_exc = exc
            continue

        # Attempt 1 on this provider, plus 1 repair retry if malformed/None on primary.
        max_attempts = 2 if idx == 0 else 1
        for attempt in range(max_attempts):
            try:
                call_msgs = list(messages)
                if attempt > 0:
                    call_msgs.append(
                        HumanMessage(
                            content="Your previous response was empty or invalid. Return valid structured output matching the schema."
                        )
                    )
                structured = llm.with_structured_output(schema)
                result = structured.invoke(call_msgs)
                if result is None:
                    raise ValueError(f"Structured output returned None for {schema.__name__}.")
                return result
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Structured output attempt %d/%d on provider=%s failed for %s: %s",
                    attempt + 1,
                    max_attempts,
                    provider,
                    schema.__name__,
                    exc,
                )

        # If native tool-calling structured output returned None, try strict JSON-text validation on same provider.
        try:
            schema_json = json.dumps(schema.model_json_schema())
            json_msgs = list(messages) + [
                HumanMessage(
                    content=(
                        f"Return ONLY raw JSON (no markdown fences, no commentary) strictly matching this JSON schema:\n{schema_json}"
                    )
                )
            ]
            raw_resp = llm.invoke(json_msgs)
            raw_text = str(getattr(raw_resp, "content", "") or "").strip()
            if raw_text.startswith("```"):
                raw_text = raw_text.strip("`").lstrip("json").strip()
            if raw_text:
                return schema.model_validate_json(raw_text)
        except Exception as json_exc:
            last_exc = json_exc
            logger.warning("JSON-schema fallback parse failed on provider=%s for %s: %s", provider, schema.__name__, json_exc)

    if last_exc is not None:
        raise last_exc
    raise ValueError(f"Failed to invoke structured output for {schema.__name__}.")


def _infer_country_code(location: str) -> str:
    """Best-effort country code inference from a location string."""
    loc = location.lower()
    if any(k in loc for k in ("uk", "united kingdom", "london", "manchester", "england", "scotland")):
        return "gb"
    if any(k in loc for k in ("india", "bangalore", "bengaluru", "mumbai", "delhi", "hyderabad", "pune")):
        return "in"
    if any(k in loc for k in ("canada", "toronto", "vancouver", "montreal", "ontario")):
        return "ca"
    if any(k in loc for k in ("australia", "sydney", "melbourne", "brisbane")):
        return "au"
    if any(k in loc for k in ("germany", "berlin", "munich", "frankfurt", "deutschland")):
        return "de"
    if any(k in loc for k in ("singapore",)):
        return "sg"
    return "us"


def _is_vague_answer(value: str) -> bool:
    """Return True if a user's clarification answer is empty or non-specific."""
    cleaned = value.strip().lower()
    return not cleaned or cleaned in _VAGUE_ANSWERS


def _normalize_answers(
    questions: list[str],
    raw_answers: Any,
) -> tuple[list[str], dict[str, str], list[str]]:
    """Normalize user resume payload from Command(resume=...) into (questions, answers, notes)."""
    notes: list[str] = []
    parsed: dict[str, str] = {}
    final_questions = list(questions)

    if isinstance(raw_answers, dict) and raw_answers:
        # Preserve the exact questions the user answered in case the node replayed before interrupt().
        final_questions = [str(k).strip() for k in raw_answers.keys()]
        for q, raw_val in raw_answers.items():
            q_str = str(q).strip()
            val = str(raw_val or "").strip()
            if not val:
                notes.append(f"No clear answer provided for clarification question: '{q_str}'")
            elif _is_vague_answer(val):
                notes.append(
                    f"User gave a broad/non-specific answer ('{val}') for '{q_str}'; using broad market defaults."
                )
            parsed[q_str] = val or "Not specified"
    elif isinstance(raw_answers, list):
        for idx, q in enumerate(questions):
            val = str(raw_answers[idx]).strip() if idx < len(raw_answers) else ""
            if not val:
                notes.append(f"No clear answer provided for clarification question: '{q}'")
            elif _is_vague_answer(val):
                notes.append(
                    f"User gave a broad/non-specific answer ('{val}') for '{q}'; using broad market defaults."
                )
            parsed[q] = val or "Not specified"
    elif isinstance(raw_answers, str):
        text = raw_answers.strip()
        if not text:
            notes.append("User submitted an empty clarification response.")
        elif _is_vague_answer(text):
            notes.append(
                f"User gave a broad/non-specific clarification response ('{text}'); using broad market defaults."
            )
        for q in questions:
            parsed[q] = text or "Not specified"
    else:
        notes.append("Clarification response was missing or in an unexpected format.")
        for q in questions:
            parsed[q] = "Not specified"

    return final_questions, parsed, notes


def intake_node(state: AgentState, *, store: Optional[BaseStore] = None) -> dict[str, Any]:
    """Receive and validate the hiring request, applying/persisting LangGraph Store preferences."""
    user_id = (state.get("user_id") or "default_user").strip() or "default_user"
    role = (state.get("role") or "").strip()
    location = (state.get("location") or "").strip()
    experience = (state.get("experience") or "Mid-level").strip()
    raw_work_mode = (state.get("work_mode") or "").strip()
    raw_currency = (state.get("currency") or "").strip().upper()
    additional_requirements = (state.get("additional_requirements") or "").strip()

    errors: list[str] = list(state.get("error_messages") or [])
    run_notes: list[str] = list(state.get("run_notes") or [])

    # Long-term memory (LangGraph Store): recall or remember currency/work_mode preferences across runs.
    stored_prefs: dict[str, Any] = {}
    if store is not None:
        try:
            item = store.get((_PREF_NAMESPACE_PREFIX, user_id), "defaults")
            if item and isinstance(item.value, dict):
                stored_prefs = item.value
        except Exception as exc:
            logger.warning("Failed reading preferences from LangGraph Store: %s", exc)

    if raw_currency:
        currency = raw_currency
    elif stored_prefs.get("currency"):
        currency = str(stored_prefs["currency"]).upper()
        run_notes.append(f"Applied saved currency preference from LangGraph Store: {currency}")
    else:
        currency = "USD"

    if raw_work_mode:
        work_mode = raw_work_mode
    elif stored_prefs.get("work_mode"):
        work_mode = str(stored_prefs["work_mode"])
        run_notes.append(f"Applied saved work-mode preference from LangGraph Store: {work_mode}")
    else:
        work_mode = "Any"

    if not role:
        errors.append("Missing required field: job role.")
    if not location:
        errors.append("Missing required field: location.")

    if errors:
        logger.warning("Intake validation failed: %s", errors)
    else:
        if store is not None:
            try:
                store.put(
                    (_PREF_NAMESPACE_PREFIX, user_id),
                    "defaults",
                    {"currency": currency, "work_mode": work_mode},
                )
            except Exception as exc:
                logger.warning("Failed saving preferences to LangGraph Store: %s", exc)

        logger.info(
            "Intake validated: role=%r location=%r experience=%r work_mode=%r currency=%r",
            role,
            location,
            experience,
            work_mode,
            currency,
        )
        run_notes.append(
            f"Hiring request received: {role} | {location} | {experience} | {work_mode} | {currency}"
        )
        if additional_requirements:
            run_notes.append(f"Additional requirements noted: {additional_requirements}")

    return {
        "user_id": user_id,
        "role": role,
        "location": location,
        "experience": experience,
        "work_mode": work_mode,
        "currency": currency,
        "additional_requirements": additional_requirements,
        "require_plan_approval": bool(state.get("require_plan_approval", False)),
        "clarification_required": False,
        "clarification_reasoning": "",
        "clarification_questions": [],
        "clarification_answers": {},
        "resolved_role": role,
        "resolved_location": location,
        "search_plan": {},
        "job_postings": [],
        "retry_count": 0,
        "enough_jobs": False,
        "skill_batch_outputs": None,
        "analysis_results": {},
        "final_report": None,
        "markdown_report": "",
        "error_messages": errors,
        "run_notes": run_notes,
    }


def assess_clarity_node(state: AgentState) -> dict[str, Any]:
    """Assess request ambiguity using the LLM so a graph conditional edge can clarify or skip."""
    role = state.get("role", "")
    location = state.get("location", "")
    experience = state.get("experience", "")
    work_mode = state.get("work_mode", "")
    additional_requirements = state.get("additional_requirements", "")
    run_notes = list(state.get("run_notes") or [])
    errors = list(state.get("error_messages") or [])

    assessment: Optional[ClarificationAssessment] = None
    try:
        user_msg = (
            f"Job role: {role}\n"
            f"Location: {location}\n"
            f"Experience: {experience}\n"
            f"Work mode: {work_mode}\n"
            f"Additional requirements: {additional_requirements or 'None'}"
        )
        assessment = _invoke_structured_with_retry(
            ClarificationAssessment,
            [
                SystemMessage(content=CLARIFICATION_SYSTEM_PROMPT),
                HumanMessage(content=user_msg),
            ],
            temperature=0.0,
        )
    except Exception as exc:
        logger.warning("Clarification LLM call failed; proceeding without clarification: %s", exc)
        errors.append(f"Clarification check skipped due to LLM error: {exc}")
        run_notes.append("Clarification LLM check failed; proceeded with original inputs.")
        return {
            "clarification_required": False,
            "clarification_reasoning": "",
            "clarification_questions": [],
            "clarification_answers": {},
            "run_notes": run_notes,
            "error_messages": errors,
        }

    if not assessment or not assessment.clarification_required or not assessment.questions:
        logger.info("Hiring request is clear; routing will skip clarification_node.")
        run_notes.append("Hiring request assessed as clear; no clarification needed.")
        return {
            "clarification_required": False,
            "clarification_reasoning": assessment.reasoning if assessment else "",
            "clarification_questions": [],
            "clarification_answers": {},
            "run_notes": run_notes,
        }

    questions = assessment.questions[:3]
    logger.info("Request assessed as ambiguous; routing to clarification_node (%d questions).", len(questions))
    return {
        "clarification_required": True,
        "clarification_reasoning": assessment.reasoning,
        "clarification_questions": questions,
        "clarification_answers": {},
        "run_notes": run_notes,
    }


def clarification_node(state: AgentState) -> dict[str, Any]:
    """HITL pause node: calls interrupt() with clarifying questions and resumes with answers."""
    questions = list(state.get("clarification_questions") or [])[:3]
    reasoning = state.get("clarification_reasoning") or ""
    run_notes = list(state.get("run_notes") or [])

    if not questions:
        return {
            "clarification_required": False,
            "clarification_answers": {},
            "run_notes": run_notes,
        }

    logger.info("Pausing graph via interrupt() with %d clarifying question(s).", len(questions))
    # LangGraph HITL pause: execution stops here and resumes when Command(resume=answers) is sent.
    raw_answers = interrupt(
        {
            "questions": questions,
            "reasoning": reasoning,
        }
    )

    final_questions, parsed_answers, answer_notes = _normalize_answers(questions, raw_answers)
    run_notes.append(f"Clarification completed with {len(final_questions)} question(s).")
    run_notes.extend(answer_notes)

    return {
        "clarification_required": True,
        "clarification_questions": final_questions,
        "clarification_answers": parsed_answers,
        "run_notes": run_notes,
    }


def search_planning_node(state: AgentState) -> dict[str, Any]:
    """Generate a structured Adzuna search plan from inputs and clarification answers."""
    role = state.get("role", "")
    location = state.get("location", "")
    experience = state.get("experience", "")
    work_mode = state.get("work_mode", "")
    additional_requirements = state.get("additional_requirements", "")
    answers = state.get("clarification_answers") or {}
    run_notes = list(state.get("run_notes") or [])

    plan_dict: dict[str, Any]
    try:
        answers_text = "\n".join(f"- {q}: {a}" for q, a in answers.items()) or "None"
        prompt_text = (
            f"Role: {role}\n"
            f"Location: {location}\n"
            f"Experience: {experience}\n"
            f"Work mode: {work_mode}\n"
            f"Additional requirements: {additional_requirements or 'None'}\n"
            f"Clarification answers:\n{answers_text}"
        )
        plan = _invoke_structured_with_retry(
            SearchPlan,
            [
                SystemMessage(content=SEARCH_PLANNING_SYSTEM_PROMPT),
                HumanMessage(content=prompt_text),
            ],
            temperature=0.0,
        )
        country = plan.country_code.strip().lower()
        if country not in SUPPORTED_COUNTRIES:
            country = _infer_country_code(plan.location_query or location)

        plan_dict = plan.model_dump()
        plan_dict["country_code"] = country
    except Exception as exc:
        logger.warning("Search planning LLM failed; using deterministic fallback: %s", exc)
        country = _infer_country_code(location)
        clean_loc = "" if location.lower() in {"remote", "anywhere", "any"} else location
        plan_dict = {
            "country_code": country,
            "keywords": role,
            "title_variations": [role.replace("Senior ", "").replace("Staff ", "").strip()],
            "location_query": clean_loc,
            "target_postings": 30,
            "max_pages": 3,
            "experience_filter": experience,
            "work_mode_filter": work_mode,
            "notes": [f"Fallback search plan generated due to LLM error: {exc}"],
        }

    plan_dict["tried_queries"] = []
    resolved_role = (plan_dict.get("keywords") or role).strip()
    resolved_location = (plan_dict.get("location_query") or location).strip()

    run_notes.append(
        f"Search plan created: keywords={plan_dict['keywords']!r}, "
        f"country={plan_dict['country_code']!r}, location={plan_dict.get('location_query', '')!r}"
    )
    logger.info("Search plan ready: %s", plan_dict)

    return {
        "search_plan": plan_dict,
        "resolved_role": resolved_role,
        "resolved_location": resolved_location,
        "run_notes": run_notes,
    }


def plan_approval_node(state: AgentState) -> dict[str, Any]:
    """Optional second HITL pause: let the user approve or edit the search plan before fetching."""
    search_plan = dict(state.get("search_plan") or {})
    run_notes = list(state.get("run_notes") or [])

    logger.info("Pausing at plan_approval_node for user review of search plan.")
    edited = interrupt(
        {
            "type": "plan_approval",
            "search_plan": search_plan,
            "reasoning": "Review or customize the search keywords, location, country, and target volume before calling Adzuna.",
        }
    )

    if isinstance(edited, dict):
        new_kw = str(edited.get("keywords") or search_plan.get("keywords") or "").strip()
        new_loc = str(edited.get("location_query") if "location_query" in edited else search_plan.get("location_query", "")).strip()
        new_cc = str(edited.get("country_code") or search_plan.get("country_code") or "us").strip().lower()
        if new_cc not in SUPPORTED_COUNTRIES:
            new_cc = search_plan.get("country_code", "us")

        try:
            target = int(edited.get("target_postings", search_plan.get("target_postings", 30)))
            target = max(5, min(250, target))
        except (TypeError, ValueError):
            target = int(search_plan.get("target_postings", 30))

        raw_vars = edited.get("title_variations")
        if isinstance(raw_vars, str):
            variations = [v.strip() for v in raw_vars.split(",") if v.strip()]
        elif isinstance(raw_vars, list):
            variations = [str(v).strip() for v in raw_vars if str(v).strip()]
        else:
            variations = list(search_plan.get("title_variations") or [])

        changed = (
            new_kw != search_plan.get("keywords")
            or new_loc != search_plan.get("location_query")
            or new_cc != search_plan.get("country_code")
            or target != search_plan.get("target_postings")
        )
        search_plan.update(
            {
                "keywords": new_kw or search_plan.get("keywords", ""),
                "location_query": new_loc,
                "country_code": new_cc,
                "target_postings": target,
                "title_variations": variations,
            }
        )
        run_notes.append(
            "Search plan edited and approved by user."
            if changed
            else "Search plan approved by user without changes."
        )
    else:
        run_notes.append("Search plan approved by user.")

    return {
        "search_plan": search_plan,
        "resolved_role": (search_plan.get("keywords") or state.get("resolved_role") or state.get("role", "")).strip(),
        "resolved_location": (search_plan.get("location_query") or state.get("resolved_location") or state.get("location", "")).strip(),
        "run_notes": run_notes,
    }


def fetch_jobs_node(state: AgentState) -> dict[str, Any]:
    """Bind the Adzuna @tool to the LLM, execute tool calls, and deduplicate postings."""
    search_plan = dict(state.get("search_plan") or {})
    existing_jobs = list(state.get("job_postings") or [])
    errors = list(state.get("error_messages") or [])
    run_notes = list(state.get("run_notes") or [])

    keywords = search_plan.get("keywords") or state.get("resolved_role") or state.get("role", "")
    location_query = search_plan.get("location_query", "")
    country_code = search_plan.get("country_code", "us")
    target_postings = int(search_plan.get("target_postings", 30))

    tried_queries = list(search_plan.get("tried_queries") or [])
    current_signature = f"{keywords.lower()}|{location_query.lower()}|{country_code.lower()}"
    if current_signature not in tried_queries:
        tried_queries.append(current_signature)
    search_plan["tried_queries"] = tried_queries

    tool_results: list[dict[str, Any]] = []
    new_messages: list[Any] = []

    try:
        llm_with_tools = _get_llm(temperature=0.0).bind_tools([search_adzuna_jobs])
        plan_prompt = (
            f"Execute job search for this plan:\n"
            f"- role: {keywords}\n"
            f"- location: {location_query}\n"
            f"- country_code: {country_code}\n"
            f"- max_postings: {target_postings}\n"
            f"- results_per_page: 25"
        )
        ai_msg = llm_with_tools.invoke(
            [
                SystemMessage(content=FETCH_AGENT_SYSTEM_PROMPT),
                HumanMessage(content=plan_prompt),
            ]
        )
        new_messages.append(ai_msg)

        if getattr(ai_msg, "tool_calls", None):
            for tc in ai_msg.tool_calls:
                args = dict(tc.get("args") or {})
                args.setdefault("role", keywords)
                args.setdefault("country_code", country_code)
                result = search_adzuna_jobs.invoke(args)
                tool_results.append(result)
                new_messages.append(
                    ToolMessage(
                        content=json.dumps(
                            {k: v for k, v in result.items() if k != "jobs"}
                        ),
                        tool_call_id=tc["id"],
                    )
                )
        else:
            logger.info("LLM did not emit tool_calls; invoking search_adzuna_jobs directly.")
            result = search_adzuna_jobs.invoke(
                {
                    "role": keywords,
                    "location": location_query,
                    "country_code": country_code,
                    "max_postings": target_postings,
                    "results_per_page": 25,
                }
            )
            tool_results.append(result)

    except Exception as exc:
        logger.error("fetch_jobs_node LLM/tool invocation failed: %s", exc)
        errors.append(f"Job fetch failed: {exc}")
        run_notes.append(f"Job fetch encountered an error: {exc}")
        return {
            "search_plan": search_plan,
            "error_messages": errors,
            "run_notes": run_notes,
        }

    collected_new: list[dict[str, Any]] = []
    for res in tool_results:
        if res.get("status") == "error":
            err_msg = res.get("error") or "Unknown Adzuna API error."
            errors.append(err_msg)
            run_notes.append(f"Adzuna API error: {err_msg}")
        elif isinstance(res.get("jobs"), list):
            collected_new.extend(res["jobs"])

    merged = deduplicate_jobs(existing_jobs + collected_new)
    logger.info(
        "fetch_jobs_node collected %d new postings; total unique postings=%d",
        len(collected_new),
        len(merged),
    )

    return {
        "search_plan": search_plan,
        "job_postings": merged,
        "messages": new_messages,
        "error_messages": errors,
        "run_notes": run_notes,
    }


def check_postings_node(state: AgentState) -> dict[str, Any]:
    """Evaluate whether enough unique relevant postings have been collected."""
    settings = load_settings()
    postings = state.get("job_postings") or []
    retry_count = int(state.get("retry_count") or 0)
    run_notes = list(state.get("run_notes") or [])

    min_required = settings.min_job_postings
    enough = len(postings) >= min_required

    logger.info(
        "check_postings_node: count=%d required=%d enough=%s retry_count=%d",
        len(postings),
        min_required,
        enough,
        retry_count,
    )

    if not enough and retry_count >= settings.max_search_retries:
        run_notes.append(
            f"Maximum search retries ({settings.max_search_retries}) reached; "
            f"proceeding with {len(postings)} available posting(s)."
        )

    return {
        "enough_jobs": enough,
        "run_notes": run_notes,
    }


def broaden_search_node(state: AgentState) -> dict[str, Any]:
    """Expand search keywords or location scope without repeating previous queries."""
    settings = load_settings()
    retry_count = int(state.get("retry_count") or 0)
    next_retry = min(retry_count + 1, settings.max_search_retries)

    search_plan = dict(state.get("search_plan") or {})
    tried_queries = set(search_plan.get("tried_queries") or [])
    country_code = search_plan.get("country_code", "us")
    current_keywords = search_plan.get("keywords") or state.get("resolved_role") or state.get("role", "")
    current_location = search_plan.get("location_query", "")
    variations = list(search_plan.get("title_variations") or [])
    run_notes = list(state.get("run_notes") or [])

    new_keywords = current_keywords
    new_location = current_location

    # Candidate 1: Try an unused title variation in the same location.
    found_new = False
    for var in variations:
        sig = f"{var.lower()}|{current_location.lower()}|{country_code.lower()}"
        if sig not in tried_queries:
            new_keywords = var
            found_new = True
            break

    # Candidate 2: Broaden location to country-wide (empty location_query).
    if not found_new and current_location:
        sig = f"{current_keywords.lower()}||{country_code.lower()}"
        if sig not in tried_queries:
            new_location = ""
            found_new = True

    # Candidate 3: Ask the LLM to broaden using BROADEN_SEARCH_SYSTEM_PROMPT (with deterministic fallback).
    if not found_new:
        try:
            broaden_prompt = (
                f"Current search plan: keywords={current_keywords!r}, location_query={current_location!r}, "
                f"country_code={country_code!r}, title_variations={variations}\n"
                f"Tried queries (never repeat): {sorted(tried_queries)}\n"
                f"Current retry_count: {retry_count}"
            )
            broadened_plan = _invoke_structured_with_retry(
                SearchPlan,
                [
                    SystemMessage(content=BROADEN_SEARCH_SYSTEM_PROMPT),
                    HumanMessage(content=broaden_prompt),
                ],
                temperature=0.0,
            )
            cand_kw = (broadened_plan.keywords or current_keywords).strip()
            cand_loc = (broadened_plan.location_query or "").strip()
            cand_cc = (broadened_plan.country_code or country_code).strip().lower()
            if cand_cc not in SUPPORTED_COUNTRIES:
                cand_cc = country_code
            cand_sig = f"{cand_kw.lower()}|{cand_loc.lower()}|{cand_cc}"
            if cand_sig not in tried_queries:
                new_keywords = cand_kw
                new_location = cand_loc
                country_code = cand_cc
                found_new = True
        except Exception as exc:
            logger.info("LLM broaden_search fallback triggered: %s", exc)

    # Candidate 4: Deterministic seniority stripping + country-wide search.
    if not found_new:
        simplified = current_keywords
        for prefix in ("Senior ", "Staff ", "Principal ", "Lead ", "Junior ", "Sr. ", "Jr. "):
            simplified = simplified.replace(prefix, "")
        simplified = simplified.strip() or current_keywords
        new_keywords = simplified
        new_location = ""

    search_plan["keywords"] = new_keywords
    search_plan["location_query"] = new_location
    search_plan["country_code"] = country_code
    run_notes.append(
        f"Broadening search (retry {next_retry}/{settings.max_search_retries}): "
        f"keywords={new_keywords!r}, location={new_location or 'country-wide'!r}"
    )
    logger.info("broaden_search_node -> retry=%d keywords=%r location=%r", next_retry, new_keywords, new_location)

    return {
        "retry_count": next_retry,
        "search_plan": search_plan,
        "run_notes": run_notes,
    }


def prepare_analysis_node(state: AgentState) -> dict[str, Any]:
    """Reset skill batch accumulator before fanning out via LangGraph Send."""
    return {"skill_batch_outputs": None}


def extract_skill_batch_node(payload: dict[str, Any]) -> dict[str, Any]:
    """Worker node invoked in parallel via LangGraph Send for a single posting batch."""
    batch = list(payload.get("batch") or [])
    batch_index = int(payload.get("batch_index", 0))

    llm: Optional[BaseChatModel] = None
    try:
        llm = _get_llm(temperature=0.0)
    except Exception as exc:
        logger.info("LLM unavailable for batch %d skill extraction; using taxonomy regex: %s", batch_index, exc)

    skill_map = extract_skill_batch(batch, llm=llm)
    serializable_map = {skill: sorted(pids) for skill, pids in skill_map.items()}
    return {
        "skill_batch_outputs": [
            {
                "batch_index": batch_index,
                "skill_to_ids": serializable_map,
            }
        ]
    }


def analysis_node(state: AgentState) -> dict[str, Any]:
    """Run demand & salary analysis and merge parallel Send skill-batch outputs."""
    postings = state.get("job_postings") or []
    currency = state.get("currency") or "USD"
    run_notes = list(state.get("run_notes") or [])
    batch_outputs = list(state.get("skill_batch_outputs") or [])

    demand = analyze_demand(postings)
    salary = analyze_salaries(postings, preferred_currency=currency)

    if batch_outputs:
        ordered = sorted(batch_outputs, key=lambda item: int(item.get("batch_index", 0)))
        skills = merge_skill_batches(
            [item.get("skill_to_ids", {}) for item in ordered],
            total_postings=demand["total_postings"],
            top_n=15,
        )
    else:
        llm: Optional[BaseChatModel] = None
        try:
            llm = _get_llm(temperature=0.0)
        except Exception:
            llm = None
        skills = analyze_skills(postings, batch_size=50, top_n=15, llm=llm)

    if len(postings) > 200:
        run_notes.append(
            f"Processed {len(postings)} postings in {skills['batches_processed']} batches without double counting."
        )
    run_notes.extend(salary.get("assumptions", []))

    analysis_results = {
        "demand": demand,
        "salary": salary,
        "skills": skills,
    }
    logger.info(
        "analysis_node complete: postings=%d, salary_count=%d, top_skills=%d, skill_batches=%d",
        demand["total_postings"],
        salary["postings_with_salary"],
        len(skills["top_skills"]),
        skills["batches_processed"],
    )

    return {
        "analysis_results": analysis_results,
        "run_notes": run_notes,
    }


def report_node(state: AgentState, *, store: Optional[BaseStore] = None) -> dict[str, Any]:
    """Generate the Pydantic-validated MarketReport in JSON and Markdown formats."""
    role = state.get("resolved_role") or state.get("role", "")
    location = state.get("resolved_location") or state.get("location", "")
    original_role = state.get("role", "")
    original_location = state.get("location", "")
    additional_requirements = state.get("additional_requirements", "")
    postings = state.get("job_postings") or []
    errors = list(state.get("error_messages") or [])
    run_notes = list(state.get("run_notes") or [])
    questions = list(state.get("clarification_questions") or [])
    answers = dict(state.get("clarification_answers") or {})
    analysis_results = dict(state.get("analysis_results") or {})

    # Do not silently generate a successful report when data fetch failed and 0 postings exist.
    if errors and len(postings) == 0:
        logger.error("Aborting report generation due to upstream errors with 0 postings: %s", errors)
        error_md = "\n".join(
            [
                "# Talent Market Brief — Execution Failed",
                "",
                "Unable to generate a market report because job data retrieval failed:",
                *[f"- {err}" for err in errors],
            ]
        )
        return {
            "final_report": None,
            "markdown_report": error_md,
            "error_messages": errors,
            "run_notes": run_notes,
        }

    report: Optional[MarketReport] = None
    try:
        # Strip bulky raw posting_ids arrays from the LLM prompt; ground_report_to_analysis attaches them in Python.
        compact_skills = [
            {k: v for k, v in item.items() if k != "posting_ids"}
            for item in (analysis_results.get("skills") or {}).get("top_skills", [])
        ]
        compact_analysis = {
            "demand": analysis_results.get("demand", {}),
            "salary": analysis_results.get("salary", {}),
            "skills": {
                **(analysis_results.get("skills") or {}),
                "top_skills": compact_skills,
            },
        }
        payload = {
            "request": {
                "original_role": original_role,
                "original_location": original_location,
                "clarified_role": role,
                "clarified_location": location,
                "experience": state.get("experience"),
                "work_mode": state.get("work_mode"),
                "preferred_currency": state.get("currency"),
                "additional_requirements": additional_requirements or None,
            },
            "analysis_results": compact_analysis,
            "clarification": {
                "questions_asked": questions,
                "answers": answers,
            },
            "assumptions": run_notes,
        }
        report = _invoke_structured_with_retry(
            MarketReport,
            [
                SystemMessage(content=REPORT_SYSTEM_PROMPT),
                HumanMessage(content=json.dumps(payload, indent=2)),
            ],
            temperature=0.1,
        )
        report = ground_report_to_analysis(
            report,
            analysis_results=analysis_results,
            total_postings=len(postings),
            postings=postings,
        )
        # Ensure exact Q&A & posting count fidelity in RunNotes regardless of LLM formatting.
        report = report.model_copy(
            update={
                "run_notes": report.run_notes.model_copy(
                    update={
                        "questions_asked": questions,
                        "answers": answers,
                        "postings_analyzed": len(postings),
                        "assumptions": report.run_notes.assumptions or run_notes,
                    }
                )
            }
        )
    except Exception as exc:
        logger.warning("Report LLM synthesis failed; using deterministic fallback report: %s", exc)
        errors.append(f"Report LLM synthesis failed (fallback used): {exc}")
        report = build_fallback_report(
            role=role,
            location=location,
            analysis_results=analysis_results,
            questions_asked=questions,
            answers=answers,
            assumptions=run_notes,
            postings=postings,
        )

    markdown_text = render_markdown_report(report)
    return {
        "final_report": report.model_dump(),
        "markdown_report": markdown_text,
        "error_messages": errors,
        "run_notes": run_notes,
    }
