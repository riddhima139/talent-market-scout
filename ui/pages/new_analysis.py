"""Page 2: New Market Analysis & LangGraph HITL Execution."""

from __future__ import annotations

import html
from typing import Any, Callable

import streamlit as st
from langgraph.types import Command

from config import get_logger
from tools.jobs_api import SUPPORTED_COUNTRIES
from ui.components import render_page_header

logger = get_logger(__name__)

_STEPPER_STAGES: list[tuple[str, str]] = [
    ("intake_node", "1. Request"),
    ("clarification_node", "2. Clarify"),
    ("fetch_jobs_node", "3. Plan & Search"),
    ("analysis_node", "4. Analyze"),
    ("report_node", "5. Final Brief"),
]

_DEMO_PRESETS: list[dict[str, str]] = [
    {
        "label": "Clear: Data Analyst · Bangalore",
        "role": "Data Analyst",
        "location": "Bangalore",
        "experience": "Mid-level (2-4 years)",
        "work_mode": "Hybrid",
        "currency": "INR",
        "notes": "SQL, Python, and BI dashboarding preferred.",
    },
    {
        "label": "HITL Demo: Engineer · Texas",
        "role": "Engineer",
        "location": "Texas",
        "experience": "Mid-level (2-4 years)",
        "work_mode": "Any",
        "currency": "USD",
        "notes": "",
    },
    {
        "label": "Senior Tech: Backend Python · Austin",
        "role": "Senior Backend Python Engineer",
        "location": "Austin, TX",
        "experience": "Senior (5+ years)",
        "work_mode": "Hybrid",
        "currency": "USD",
        "notes": "FastAPI, PostgreSQL, Docker, AWS.",
    },
]


def _render_progress_stepper(
    completed_nodes: list[str],
    is_paused: bool,
    pause_type: str = "clarification",
) -> None:
    """Render a sleek single-row horizontal stepper inside one HTML block."""
    completed_set = set(completed_nodes)
    pills_html: list[str] = []
    for node_key, label in _STEPPER_STAGES:
        if node_key in completed_set:
            cls = "tms-step-done"
        elif is_paused and (
            (pause_type == "plan_approval" and node_key == "fetch_jobs_node")
            or (pause_type != "plan_approval" and node_key == "clarification_node")
        ):
            cls = "tms-step-active"
        else:
            cls = "tms-step-pending"
        pills_html.append(f'<div class="tms-step-pill {cls}">{html.escape(label)}</div>')

    st.markdown(f'<div class="tms-stepper">{"".join(pills_html)}</div>', unsafe_allow_html=True)


def _get_saved_preferences() -> dict[str, str]:
    """Read persisted user preferences from LangGraph Store if available."""
    try:
        from app import get_scout_store

        store = get_scout_store()
        item = store.get(("user_preferences", "default_user"), "defaults")
        if item and isinstance(item.value, dict):
            return {k: str(v) for k, v in item.value.items()}
    except Exception:
        pass
    return {}


def _render_plan_approval_form(
    payload: dict[str, Any],
    run_graph_stream: Callable[[Any], None],
    reset_session: Callable[[], None],
    navigate_to: Callable[[str], None],
) -> None:
    """Render the optional second HITL pause for reviewing/editing the Adzuna search plan."""
    _render_progress_stepper(
        st.session_state.get("completed_nodes", []),
        is_paused=True,
        pause_type="plan_approval",
    )
    plan: dict[str, Any] = payload.get("search_plan") or {}
    reasoning = payload.get("reasoning") or "Review or customize the search plan before querying Adzuna."

    st.markdown(
        f'<div class="tms-surface-card">'
        f'<div class="tms-card-title">Review & Approve Search Plan</div>'
        f'<p class="tms-card-body">{html.escape(reasoning)}</p>'
        f'</div>',
        unsafe_allow_html=True,
    )

    country_choices = sorted(SUPPORTED_COUNTRIES)
    default_cc = str(plan.get("country_code") or "us").lower()
    cc_idx = country_choices.index(default_cc) if default_cc in country_choices else country_choices.index("us")

    with st.form("hitl_plan_approval_form", border=True):
        c1, c2 = st.columns(2)
        with c1:
            keywords = st.text_input("Primary Search Keywords", value=str(plan.get("keywords") or ""))
            country_code = st.selectbox("Adzuna Country Code", options=country_choices, index=cc_idx)
        with c2:
            location_query = st.text_input(
                "Location Filter (leave empty for country-wide)",
                value=str(plan.get("location_query") or ""),
            )
            target_postings = st.number_input(
                "Target Postings",
                min_value=5,
                max_value=250,
                value=int(plan.get("target_postings") or 30),
                step=5,
            )

        title_variations = st.text_input(
            "Fallback Title Variations (comma-separated)",
            value=", ".join(plan.get("title_variations") or []),
        )

        b_ok, b_cancel = st.columns([3, 1])
        with b_ok:
            approve_clicked = st.form_submit_button(
                "Approve & Fetch Live Postings",
                type="primary",
                use_container_width=True,
            )
        with b_cancel:
            cancel_clicked = st.form_submit_button("Start Over", use_container_width=True)

    if cancel_clicked:
        reset_session()
        st.rerun()

    if approve_clicked:
        if not keywords.strip():
            st.warning("Primary search keywords cannot be empty.")
            return
        resume_payload = {
            "keywords": keywords.strip(),
            "location_query": location_query.strip(),
            "country_code": country_code,
            "target_postings": int(target_postings),
            "title_variations": title_variations,
        }
        try:
            run_graph_stream(Command(resume=resume_payload))
            if not st.session_state.get("interrupt_payload") and st.session_state.get("phase") == "results":
                navigate_to("Overview")
            st.rerun()
        except Exception as exc:
            logger.error("Plan approval resume failed: %s", exc)
            st.error(f"Could not resume analysis: {exc}")


def render_new_analysis_page(
    run_graph_stream: Callable[[Any], None],
    reset_session: Callable[[], None],
    navigate_to: Callable[[str], None],
) -> None:
    """Render the New Market Analysis hiring form and clean HITL clarification flow."""
    render_page_header(
        "New Market Analysis",
        "Enter your hiring criteria to generate a real-time talent market intelligence report.",
    )

    if st.session_state.get("pending_input") is not None:
        initial_input = st.session_state.pop("pending_input")
        try:
            run_graph_stream(initial_input)
            if not st.session_state.get("interrupt_payload") and st.session_state.get("phase") == "results":
                navigate_to("Overview")
                st.rerun()
        except Exception as exc:
            logger.error("Graph execution failed: %s", exc)
            st.error(f"Could not complete analysis: {exc}")
            return

    payload = st.session_state.get("interrupt_payload")
    if payload:
        if isinstance(payload, dict) and payload.get("type") == "plan_approval":
            _render_plan_approval_form(payload, run_graph_stream, reset_session, navigate_to)
            return

        _render_progress_stepper(st.session_state.get("completed_nodes", []), is_paused=True)

        questions: list[str] = payload.get("questions", [])
        reasoning: str = payload.get("reasoning", "")

        st.markdown(
            f'<div class="tms-surface-card">'
            f'<div class="tms-card-title">Help Us Refine Your Search</div>'
            f'<p class="tms-card-body">{html.escape(reasoning or "Please answer the short questions below so we can pull more accurate market data.")}</p>'
            f'</div>',
            unsafe_allow_html=True,
        )

        with st.form("hitl_clarification_form", border=True):
            answers: dict[str, str] = {}
            for idx, question in enumerate(questions):
                answers[question] = st.text_input(
                    f"Question {idx + 1}: {question}",
                    key=f"hitl_q_{idx}",
                )

            c_sub, c_cancel = st.columns([3, 1])
            with c_sub:
                resume_clicked = st.form_submit_button(
                    "Continue Analysis",
                    type="primary",
                    use_container_width=True,
                )
            with c_cancel:
                cancel_clicked = st.form_submit_button(
                    "Start Over",
                    use_container_width=True,
                )

        if cancel_clicked:
            reset_session()
            st.rerun()

        if resume_clicked:
            if not any(v.strip() for v in answers.values()):
                st.warning("Please answer at least one question to continue.")
                return
            try:
                run_graph_stream(Command(resume=answers))
                if not st.session_state.get("interrupt_payload") and st.session_state.get("phase") == "results":
                    navigate_to("Overview")
                st.rerun()
            except Exception as exc:
                logger.error("Graph resume failed: %s", exc)
                st.error(f"Could not resume analysis: {exc}")
        return

    graph_state = st.session_state.get("graph_state") or {}
    errors = graph_state.get("error_messages") or []
    if errors and graph_state.get("final_report") is None:
        st.error("Unable to complete the previous analysis:")
        for err in errors:
            st.write(f"- {err}")

    # One-Click Demo Presets for quick testing & live walkthroughs
    st.caption("Quick Demo Presets (click to pre-fill):")
    preset_cols = st.columns(len(_DEMO_PRESETS))
    for idx, preset in enumerate(_DEMO_PRESETS):
        with preset_cols[idx]:
            if st.button(preset["label"], key=f"preset_btn_{idx}", use_container_width=True):
                st.session_state["form_role"] = preset["role"]
                st.session_state["form_location"] = preset["location"]
                st.session_state["form_experience"] = preset["experience"]
                st.session_state["form_work_mode"] = preset["work_mode"]
                st.session_state["form_currency"] = preset["currency"]
                st.session_state["form_notes"] = preset["notes"]
                st.rerun()

    saved_prefs = _get_saved_preferences()
    exp_options = [
        "Entry / Junior (0-2 years)",
        "Mid-level (2-4 years)",
        "Senior (5+ years)",
        "Staff / Principal",
        "Lead / Manager",
    ]
    currency_options = ["USD", "GBP", "EUR", "INR", "CAD", "AUD", "SGD"]
    work_mode_options = ["Remote", "Hybrid", "On-site", "Any"]

    default_exp = st.session_state.get("form_experience", exp_options[1])
    exp_index = exp_options.index(default_exp) if default_exp in exp_options else 1

    saved_curr = st.session_state.get("form_currency") or saved_prefs.get("currency", "USD")
    curr_index = currency_options.index(saved_curr) if saved_curr in currency_options else 0

    saved_wm = st.session_state.get("form_work_mode") or saved_prefs.get("work_mode", "Hybrid")
    wm_index = work_mode_options.index(saved_wm) if saved_wm in work_mode_options else 1

    with st.form("hiring_request_form", border=True):
        st.subheader("Hiring Request Parameters")
        col1, col2 = st.columns(2)

        with col1:
            role = st.text_input(
                "Job Title *",
                value=st.session_state.get("form_role", ""),
                placeholder="e.g., Senior Python Engineer, Data Analyst",
            )
            experience = st.selectbox(
                "Experience Level",
                options=exp_options,
                index=exp_index,
            )
            currency = st.selectbox(
                "Preferred Currency",
                options=currency_options,
                index=curr_index,
            )

        with col2:
            location = st.text_input(
                "Location *",
                value=st.session_state.get("form_location", ""),
                placeholder="e.g., Austin, TX | Bangalore | London, UK",
            )
            work_mode = st.selectbox(
                "Work Mode",
                options=work_mode_options,
                index=wm_index,
            )
            require_plan_approval = st.checkbox(
                "Review & edit search plan before fetching (HITL Step 2b)",
                value=False,
                help="Optional second human-in-the-loop pause allowing you to inspect or edit Adzuna keywords, country, and target volume before fetching.",
            )

        additional_requirements = st.text_area(
            "Optional Additional Requirements",
            value=st.session_state.get("form_notes", ""),
            placeholder="e.g., Must have AWS and PostgreSQL experience, fintech domain preferred...",
            height=90,
        )

        submitted = st.form_submit_button(
            "Generate Market Intelligence Report",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        clean_role = role.strip()
        clean_location = location.strip()
        if len(clean_role) < 2 or len(clean_location) < 2:
            st.error("Please enter both a valid Job Title and Location (at least 2 characters).")
            return

        for k in ("form_role", "form_location", "form_experience", "form_work_mode", "form_currency", "form_notes"):
            st.session_state.pop(k, None)

        reset_session()
        st.session_state.pending_input = {
            "user_id": "default_user",
            "role": clean_role,
            "location": clean_location,
            "experience": experience,
            "work_mode": work_mode,
            "currency": currency,
            "additional_requirements": additional_requirements.strip(),
            "require_plan_approval": require_plan_approval,
        }
        st.session_state.phase = "execution"
        st.rerun()
