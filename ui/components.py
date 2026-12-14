"""Reusable UI components for Talent Market Scout AI."""

from __future__ import annotations

import html
from typing import Any, Optional

import streamlit as st


def render_page_header(title: str, subtitle: str) -> None:
    """Render a consistent enterprise page header."""
    st.markdown(
        f'<div class="tms-page-header">'
        f'<h1 class="tms-page-title">{html.escape(title)}</h1>'
        f'<p class="tms-page-subtitle">{html.escape(subtitle)}</p>'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_context_strip(state: dict[str, Any], last_updated: Optional[str] = None) -> None:
    """Display the active hiring analysis context pills."""
    role = html.escape(str(state.get("role") or "—"))
    location = html.escape(str(state.get("location") or "—"))
    experience = html.escape(str(state.get("experience") or "—"))
    work_mode = html.escape(str(state.get("work_mode") or "—"))
    currency = html.escape(str(state.get("currency") or "USD"))
    updated = html.escape(str(last_updated or "Active session"))

    st.markdown(
        f'<div class="tms-context-strip">'
        f'<span class="tms-context-pill"><strong>Role:</strong> {role}</span>'
        f'<span class="tms-context-pill"><strong>Location:</strong> {location}</span>'
        f'<span class="tms-context-pill"><strong>Experience:</strong> {experience}</span>'
        f'<span class="tms-context-pill"><strong>Work Mode:</strong> {work_mode}</span>'
        f'<span class="tms-context-pill"><strong>Currency:</strong> {currency}</span>'
        f'<span class="tms-context-pill"><strong>Last Updated:</strong> {updated}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )


def _kpi_card_html(label: str, value: str, sub: str = "", icon: str = "•") -> str:
    """Return single-line HTML markup for one uniform KPI card (no 4-space Markdown indents)."""
    return (
        f'<div class="tms-kpi-card">'
        f'<div class="tms-kpi-top">'
        f'<span class="tms-kpi-label">{html.escape(label)}</span>'
        f'<span class="tms-kpi-icon">{html.escape(icon)}</span>'
        f'</div>'
        f'<div class="tms-kpi-value" title="{html.escape(value)}">{html.escape(value)}</div>'
        f'<div class="tms-kpi-sub">{html.escape(sub)}</div>'
        f'</div>'
    )


def render_kpi_card(label: str, value: str, sub: str = "", icon: str = "•") -> None:
    """Render a single styled SaaS KPI metric card."""
    st.markdown(_kpi_card_html(label, value, sub, icon), unsafe_allow_html=True)


def render_kpi_grid(cards: list[tuple[str, str, str, str]]) -> None:
    """Render a CSS Grid of equal-height, equal-width KPI cards.

    Each tuple in `cards` is `(label, value, subtitle, icon)`.
    """
    grid_cls = "tms-kpi-grid-6" if len(cards) == 6 else "tms-kpi-grid-4"
    cards_html = "".join(_kpi_card_html(lbl, val, sub, ico) for lbl, val, sub, ico in cards)
    st.markdown(f'<div class="tms-kpi-grid {grid_cls}">{cards_html}</div>', unsafe_allow_html=True)


def badge_html(label: str, kind: str = "auto") -> str:
    """Return HTML span for a semantic status badge."""
    norm = label.strip().lower()
    if kind == "auto":
        if norm in {"high", "favourable", "ok", "ready"}:
            cls = "badge-green"
        elif norm in {"medium", "competitive", "warning"}:
            cls = "badge-amber"
        elif norm in {"low", "hard to fill", "error"}:
            cls = "badge-red"
        else:
            cls = "badge-indigo"
    else:
        cls = f"badge-{kind}"
    return f'<span class="tms-badge {cls}">{html.escape(label)}</span>'


def render_empty_analysis_state(on_navigate_key: str = "empty_cta") -> bool:
    """Render a clean onboarding empty state when no analysis has been run yet.

    Returns True if the user clicks the CTA button to start a new analysis.
    """
    st.markdown(
        '<div class="tms-hero">'
        '<div class="tms-hero-title">Launch an Evidence-Backed Talent Market Brief</div>'
        '<p class="tms-hero-sub">'
        'Turn any hiring request into live Adzuna job benchmarks, annualized P25–P75 salary bands, '
        'batched skill demand, and structured client-ready recommendations.'
        '</p>'
        '<div class="tms-flow-grid">'
        '<div class="tms-flow-step">'
        '<div class="tms-flow-step-num">Step 1 · Intake & Clarify</div>'
        '<div class="tms-flow-step-title">Smart Ambiguity Check</div>'
        '<div class="tms-flow-step-desc">Clear requests run end-to-end; vague roles or states pause via LangGraph interrupt() for 1–3 targeted answers.</div>'
        '</div>'
        '<div class="tms-flow-step">'
        '<div class="tms-flow-step-num">Step 2 · Live Adzuna Search</div>'
        '<div class="tms-flow-step-title">Bounded Auto-Broadening</div>'
        '<div class="tms-flow-step-desc">Tool-bound job fetching deduplicates postings and broadens sparse searches automatically up to 2 retries.</div>'
        '</div>'
        '<div class="tms-flow-step">'
        '<div class="tms-flow-step-num">Step 3 · Grounded Brief</div>'
        '<div class="tms-flow-step-title">Parallel Skill & Pay Analytics</div>'
        '<div class="tms-flow-step-desc">LangGraph Send workers extract skills across batches, compute exact percentiles, and export JSON & Markdown.</div>'
        '</div>'
        '</div>'
        '</div>',
        unsafe_allow_html=True,
    )
    return st.button("New Market Analysis", type="primary", key=on_navigate_key)


def render_interrupt_banner() -> bool:
    """Show a clean, non-technical banner if clarification input is awaited."""
    if st.session_state.get("interrupt_payload"):
        st.info(
            "Your current search needs a quick clarification before generating the report."
        )
        return st.button("Answer Clarification Questions", type="primary", key="resume_banner_btn")
    return False
