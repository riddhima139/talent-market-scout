"""Page 7: AI Insights & Recommendations Page (Dark Theme)."""

from __future__ import annotations

import html
from typing import Any, Callable

import streamlit as st

from ui.components import (
    badge_html,
    render_context_strip,
    render_empty_analysis_state,
    render_interrupt_banner,
    render_page_header,
)


def render_ai_insights_page(navigate_to: Callable[[str], None]) -> None:
    """Render the executive AI insights, confidence badges, and hiring recommendations."""
    render_page_header(
        "AI Insights & Recommendations",
        "Evidence-backed market findings, role positioning, and hiring outlook.",
    )

    if render_interrupt_banner():
        navigate_to("New Market Analysis")
        st.rerun()

    state: dict[str, Any] = st.session_state.get("graph_state") or {}
    report: dict[str, Any] | None = state.get("final_report")

    if not report:
        if render_empty_analysis_state("ins_empty_cta"):
            navigate_to("New Market Analysis")
            st.rerun()
        return

    render_context_strip(state, st.session_state.get("last_updated"))

    outlook = report.get("hiring_outlook", {})
    rating = outlook.get("rating", "Competitive")

    col_sum, col_out = st.columns([1.6, 1])
    with col_sum:
        st.markdown(
            f'<div class="tms-surface-card">'
            f'<div class="tms-card-title">Executive Market Summary</div>'
            f'<p class="tms-card-body">{html.escape(report.get("summary", ""))}</p>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with col_out:
        st.markdown(
            f'<div class="tms-surface-card">'
            f'<div class="tms-card-title">Hiring Outlook &nbsp;{badge_html(rating)}</div>'
            f'<p class="tms-card-body" style="margin-top:0.4rem;">{html.escape(outlook.get("reason", ""))}</p>'
            f'</div>',
            unsafe_allow_html=True,
        )

    rec = report.get("recommendations", {})
    band = rec.get("salary_band", {})
    if band.get("currency") and band.get("min_annual") is not None and band.get("max_annual") is not None:
        band_display = f"{band['currency']} {band['min_annual']:,.0f} – {band['max_annual']:,.0f} / year"
    else:
        band_display = "Unavailable (insufficient salary disclosures)"

    top_skills = rec.get("top_skills", [])
    skills_badges = " ".join(badge_html(sk, kind="indigo") for sk in top_skills) or "None identified"

    st.markdown(
        f'<div class="tms-surface-card">'
        f'<div class="tms-card-title">Strategic Hiring Recommendations</div>'
        f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:1rem;margin-top:0.5rem;">'
        f'<div><div class="tms-kpi-label">Suggested Job Title</div>'
        f'<div style="font-size:1.12rem;font-weight:700;color:#FFFFFF;margin-top:0.2rem;">{html.escape(rec.get("suggested_job_title", "N/A"))}</div></div>'
        f'<div><div class="tms-kpi-label">Suggested Salary Band</div>'
        f'<div style="font-size:1.12rem;font-weight:700;color:#22D3EE;margin-top:0.2rem;">{html.escape(band_display)}</div>'
        f'<div class="tms-muted" style="margin-top:0.2rem;">{html.escape(band.get("note", ""))}</div></div>'
        f'</div>'
        f'<div style="margin-top:1rem;"><div class="tms-kpi-label" style="margin-bottom:0.45rem;">Top Skills to Include in Job Description</div>'
        f'<div>{skills_badges}</div></div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    skill_rows = ((state.get("analysis_results") or {}).get("skills") or {}).get("top_skills") or []
    if skill_rows:
        with st.expander("Trace Top Skills to Source Adzuna Posting IDs"):
            for item in skill_rows[:10]:
                pids = item.get("posting_ids") or []
                sample_ids = ", ".join(str(pid) for pid in pids[:8])
                more = f" (+{len(pids) - 8} more)" if len(pids) > 8 else ""
                st.markdown(
                    f"- **{item['skill']}**: `{item['posting_count']}` postings ({item['percentage']}%) — IDs: `{sample_ids}{more}`"
                )

    st.markdown("#### Key Market Insights")
    insights = report.get("insights", [])
    if not insights:
        st.info("No evidence-backed insights were generated for this run.")
        return

    for idx, ins in enumerate(insights, start=1):
        conf = ins.get("confidence", "Low")
        count = ins.get("supporting_posting_count", 0)
        finding = ins.get("finding", "")
        evidence = ins.get("evidence") or f"Supported by {count} analyzed posting(s)."

        st.markdown(
            f'<div class="tms-surface-card">'
            f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.45rem;">'
            f'<span style="font-weight:700;color:#FFFFFF;">Insight #{idx}</span>'
            f'<div>{badge_html(f"{conf} Confidence", kind="auto" if conf != "Low" else "red")}'
            f'<span class="tms-badge badge-indigo" style="margin-left:0.35rem;">{count} supporting postings</span></div>'
            f'</div>'
            f'<div style="color:#E2E8F0;font-size:0.96rem;font-weight:500;">{html.escape(finding)}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        with st.expander(f"Inspect Evidence for Insight #{idx}"):
            st.write(evidence)
            sample_ids = ins.get("supporting_posting_ids") or []
            if sample_ids:
                st.caption(f"Sample Source Posting IDs: {', '.join(str(pid) for pid in sample_ids)}")
