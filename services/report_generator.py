"""Structured JSON and Markdown report formatting with deterministic confidence & outlook."""

from __future__ import annotations

from typing import Any, Optional

from agent.schemas import (
    ConfidenceLevel,
    HiringOutlook,
    HiringRecommendations,
    MarketInsight,
    MarketReport,
    RunNotes,
    SalaryBandRecommendation,
)


def compute_confidence(supporting_posting_count: int, total_postings: int) -> ConfidenceLevel:
    """Assign High/Medium/Low confidence using transparent evidence thresholds.

    Thresholds:
    - High: >= 20 total postings analyzed AND >= 15 supporting postings.
    - Medium: >= 10 total postings analyzed AND >= 6 supporting postings.
    - Low: Fewer than 10 total postings or fewer than 6 supporting postings.
    """
    if total_postings <= 0 or supporting_posting_count <= 0:
        return "Low"
    if total_postings >= 20 and supporting_posting_count >= 15:
        return "High"
    if total_postings >= 10 and supporting_posting_count >= 6:
        return "Medium"
    return "Low"


def enforce_insight_confidence(report: MarketReport, total_postings: int) -> MarketReport:
    """Override LLM-assigned confidence levels with deterministic evidence thresholds."""
    updated_insights: list[MarketInsight] = []
    for insight in report.insights:
        clamped_count = min(insight.supporting_posting_count, max(0, total_postings))
        enforced_conf = compute_confidence(clamped_count, total_postings)
        updated_insights.append(
            MarketInsight(
                finding=insight.finding,
                confidence=enforced_conf,
                supporting_posting_count=clamped_count,
                evidence=insight.evidence
                or f"Supported by {clamped_count} of {total_postings} analyzed postings.",
            )
        )
    return report.model_copy(update={"insights": updated_insights})


def _attach_posting_ids_to_insight(
    insight: MarketInsight,
    analysis_results: dict[str, Any],
    postings: Optional[list[dict[str, Any]]] = None,
) -> list[str]:
    """Trace an insight back to concrete Adzuna posting IDs (up to 10 samples)."""
    if insight.supporting_posting_ids:
        return [str(pid) for pid in insight.supporting_posting_ids[:10]]

    haystack = f"{insight.finding} {insight.evidence}".lower()
    skill_items = (analysis_results.get("skills") or {}).get("top_skills", [])
    for item in skill_items:
        sk = str(item.get("skill") or "").strip()
        if sk and sk.lower() in haystack and item.get("posting_ids"):
            return [str(pid) for pid in item["posting_ids"][:10]]

    if not postings:
        return []

    salary = analysis_results.get("salary") or {}
    curr = salary.get("currency")
    if any(tok in haystack for tok in ("salary", "compensation", "pay", "median", "percentile")):
        sal_ids = [
            str(j["job_id"])
            for j in postings
            if j.get("job_id")
            and (j.get("currency") == curr or curr is None)
            and (
                (j.get("salary_min") is not None and float(j["salary_min"]) > 0)
                or (j.get("salary_max") is not None and float(j["salary_max"]) > 0)
            )
        ]
        if sal_ids:
            return sal_ids[:10]

    for emp in (analysis_results.get("demand") or {}).get("top_employers", []):
        emp_name = str(emp.get("employer") or "").strip()
        if emp_name and emp_name.lower() in haystack:
            emp_ids = [
                str(j["job_id"])
                for j in postings
                if j.get("job_id") and (j.get("company") or "").strip().lower() == emp_name.lower()
            ]
            if emp_ids:
                return emp_ids[:10]

    return [str(j["job_id"]) for j in postings[:10] if j.get("job_id")]


def ground_report_to_analysis(
    report: MarketReport,
    analysis_results: dict[str, Any],
    total_postings: int,
    postings: Optional[list[dict[str, Any]]] = None,
) -> MarketReport:
    """Enforce deterministic confidence, posting-ID traceability, and grounded skills/salary."""
    updated = enforce_insight_confidence(report, total_postings=total_postings)
    traced_insights = [
        ins.model_copy(
            update={
                "supporting_posting_ids": _attach_posting_ids_to_insight(
                    ins, analysis_results=analysis_results, postings=postings
                )
            }
        )
        for ins in updated.insights
    ]
    updated = updated.model_copy(update={"insights": traced_insights})

    observed_skills = [
        item["skill"]
        for item in (analysis_results.get("skills") or {}).get("top_skills", [])
        if item.get("skill")
    ]
    if observed_skills:
        observed_lookup = {s.lower(): s for s in observed_skills}
        grounded_skills: list[str] = []
        for s in updated.recommendations.top_skills:
            match = observed_lookup.get(s.strip().lower())
            if match and match not in grounded_skills:
                grounded_skills.append(match)
        if not grounded_skills:
            grounded_skills = observed_skills[:5]
        updated = updated.model_copy(
            update={
                "recommendations": updated.recommendations.model_copy(
                    update={"top_skills": grounded_skills}
                )
            }
        )

    salary = analysis_results.get("salary") or {}
    if not salary.get("salary_sufficient"):
        band = updated.recommendations.salary_band
        if band.min_annual is not None or band.max_annual is not None:
            updated = updated.model_copy(
                update={
                    "recommendations": updated.recommendations.model_copy(
                        update={
                            "salary_band": SalaryBandRecommendation(
                                currency=None,
                                min_annual=None,
                                max_annual=None,
                                note=band.note
                                or "Insufficient salary disclosures (< 3 valid observations) to recommend a reliable band.",
                            )
                        }
                    )
                }
            )
    else:
        curr = salary.get("currency")
        p25 = salary.get("p25_annual")
        p75 = salary.get("p75_annual")
        obs_min = salary.get("min_annual")
        obs_max = salary.get("max_annual")
        band = updated.recommendations.salary_band
        needs_band_fix = (
            (curr and band.currency != curr)
            or band.min_annual is None
            or band.max_annual is None
            or (obs_min is not None and band.min_annual < obs_min)
            or (obs_max is not None and band.max_annual > obs_max)
        )
        if needs_band_fix and curr and p25 is not None and p75 is not None:
            updated = updated.model_copy(
                update={
                    "recommendations": updated.recommendations.model_copy(
                        update={
                            "salary_band": SalaryBandRecommendation(
                                currency=curr,
                                min_annual=p25,
                                max_annual=p75,
                                note=f"25th–75th percentile from {salary.get('postings_with_salary', 0)} {curr} annual postings.",
                            )
                        }
                    )
                }
            )

    outlook_reason = (updated.hiring_outlook.reason or "").strip()
    if "supply" not in outlook_reason.lower():
        caveat = "Note: Job postings reflect observed employer demand rather than candidate supply."
        updated_reason = f"{outlook_reason} {caveat}".strip()
        updated = updated.model_copy(
            update={
                "hiring_outlook": updated.hiring_outlook.model_copy(
                    update={"reason": updated_reason}
                )
            }
        )

    return updated


def determine_hiring_outlook(
    demand: dict[str, Any],
    salary: dict[str, Any],
) -> HiringOutlook:
    """Determine Favourable/Competitive/Hard to fill grounded in demand & salary evidence.

    Explicitly notes that job postings measure employer demand, not candidate supply.
    """
    total = int(demand.get("total_postings", 0))
    disclosed_pct = salary.get("disclosed_percentage")
    supply_caveat = (
        "Note: Job postings reflect observed employer demand; actual candidate supply "
        "cannot be measured from job advertisements alone."
    )

    if total == 0:
        return HiringOutlook(
            rating="Hard to fill",
            reason=(
                "Zero matching postings were returned, indicating either a highly niche profile "
                f"or overly restrictive filters. {supply_caveat}"
            ),
        )

    if total < 10:
        return HiringOutlook(
            rating="Hard to fill",
            reason=(
                f"Low active posting volume ({total} postings) suggests a specialized or thin market "
                f"with limited benchmark transparency. {supply_caveat}"
            ),
        )

    if total >= 30 and (disclosed_pct is None or disclosed_pct >= 35.0):
        return HiringOutlook(
            rating="Favourable",
            reason=(
                f"Strong market activity ({total} unique postings) with clear compensation benchmarks "
                f"supports predictable sourcing. {supply_caveat}"
            ),
        )

    return HiringOutlook(
        rating="Competitive",
        reason=(
            f"Moderate-to-high employer demand ({total} unique postings) indicates active competition "
            f"across hiring companies. {supply_caveat}"
        ),
    )


def render_markdown_report(report: MarketReport) -> str:
    """Render a validated MarketReport Pydantic model into readable Markdown."""
    lines: list[str] = [
        "# Talent Market Brief",
        "",
        "## Executive Summary",
        report.summary,
        "",
        "## Market Insights",
    ]

    if report.insights:
        for idx, insight in enumerate(report.insights, start=1):
            lines.append(
                f"{idx}. **{insight.finding}** "
                f"(Confidence: `{insight.confidence}`, Supporting postings: `{insight.supporting_posting_count}`)"
            )
            if insight.evidence:
                lines.append(f"   - _Evidence:_ {insight.evidence}")
            if insight.supporting_posting_ids:
                sample_ids = ", ".join(insight.supporting_posting_ids[:5])
                lines.append(f"   - _Sample Posting IDs:_ `{sample_ids}`")
    else:
        lines.append("_No market insights were generated due to insufficient data._")

    rec = report.recommendations
    band = rec.salary_band
    if band.min_annual is not None and band.max_annual is not None and band.currency:
        salary_str = f"{band.currency} {band.min_annual:,.0f} – {band.max_annual:,.0f} / year"
    else:
        salary_str = "Unavailable (not disclosed in enough analyzed postings)"

    skills_str = ", ".join(rec.top_skills) if rec.top_skills else "None identified"

    lines.extend(
        [
            "",
            "## Recommendations",
            f"- **Suggested Job Title:** {rec.suggested_job_title}",
            f"- **Salary Band:** {salary_str} — _{band.note}_",
            f"- **Top Skills to Prioritize:** {skills_str}",
            "",
            "## Hiring Outlook",
            f"- **Rating:** **{report.hiring_outlook.rating}**",
            f"- **Reason:** {report.hiring_outlook.reason}",
            "",
            "## Run Notes",
            f"- **Postings Analyzed:** {report.run_notes.postings_analyzed}",
            f"- **Clarification Questions Asked:** {len(report.run_notes.questions_asked)}",
        ]
    )

    if report.run_notes.questions_asked:
        for q in report.run_notes.questions_asked:
            ans = report.run_notes.answers.get(q, "No answer provided")
            lines.append(f"  - Q: {q} → A: {ans}")

    if report.run_notes.assumptions:
        lines.append("- **Assumptions & Limitations:**")
        for assumption in report.run_notes.assumptions:
            lines.append(f"  - {assumption}")

    return "\n".join(lines)


def build_fallback_report(
    role: str,
    location: str,
    analysis_results: dict[str, Any],
    questions_asked: list[str],
    answers: dict[str, str],
    assumptions: list[str],
    postings: Optional[list[dict[str, Any]]] = None,
) -> MarketReport:
    """Build a deterministic, Pydantic-valid MarketReport when LLM synthesis fails or data is sparse."""
    demand = analysis_results.get("demand", {})
    salary = analysis_results.get("salary", {})
    skills = analysis_results.get("skills", {})
    total = int(demand.get("total_postings", 0))

    top_skill_items = skills.get("top_skills", [])
    top_skill_names = [item["skill"] for item in top_skill_items[:5]]
    curr = salary.get("currency")
    p25 = salary.get("p25_annual")
    p75 = salary.get("p75_annual")
    salary_sufficient = bool(salary.get("salary_sufficient", False))

    outlook = determine_hiring_outlook(demand, salary)
    insights: list[MarketInsight] = []

    if total == 0:
        summary = (
            f"No relevant job postings were found for {role} in {location} across the executed searches. "
            "Insufficient market evidence is available to establish reliable compensation or skill benchmarks."
        )
    else:
        summary = (
            f"Analyzed {total} unique postings for {role} in {location}. "
            f"Salary data was available for {salary.get('postings_with_salary', 0)} postings, "
            f"and {len(top_skill_names)} core skills appeared most frequently."
        )
        insights.append(
            MarketInsight(
                finding=f"Found {total} active relevant postings for {role} in {location}.",
                confidence=compute_confidence(total, total),
                supporting_posting_count=total,
                supporting_posting_ids=[str(j["job_id"]) for j in (postings or [])[:10] if j.get("job_id")],
                evidence=f"Deduplicated count across {len(demand.get('top_employers', []))} top employers.",
            )
        )
        if top_skill_items:
            top_s = top_skill_items[0]
            insights.append(
                MarketInsight(
                    finding=f"{top_s['skill']} is the most frequently requested skill ({top_s['percentage']}% of postings).",
                    confidence=compute_confidence(top_s["posting_count"], total),
                    supporting_posting_count=top_s["posting_count"],
                    supporting_posting_ids=[str(pid) for pid in (top_s.get("posting_ids") or [])[:10]],
                    evidence=f"Mentioned in {top_s['posting_count']} of {total} unique postings.",
                )
            )
        if salary_sufficient and curr and salary.get("median_annual") is not None:
            sal_count = int(salary["postings_with_salary"])
            insights.append(
                MarketInsight(
                    finding=f"Median annual compensation is {curr} {salary['median_annual']:,.0f}.",
                    confidence=compute_confidence(sal_count, total),
                    supporting_posting_count=sal_count,
                    evidence=f"25th–75th percentile range: {curr} {p25:,.0f}–{p75:,.0f} ({salary.get('disclosed_percentage')}% disclosure).",
                )
            )

    salary_band = SalaryBandRecommendation(
        currency=curr if salary_sufficient else None,
        min_annual=p25 if salary_sufficient else None,
        max_annual=p75 if salary_sufficient else None,
        note=(
            f"25th–75th percentile from {salary.get('postings_with_salary', 0)} {curr} annual postings."
            if salary_sufficient and curr and p25 is not None and p75 is not None
            else "Insufficient salary disclosures (< 3 valid observations) to recommend a reliable band."
        ),
    )

    report = MarketReport(
        summary=summary,
        insights=insights,
        recommendations=HiringRecommendations(
            suggested_job_title=role,
            salary_band=salary_band,
            top_skills=top_skill_names,
        ),
        hiring_outlook=outlook,
        run_notes=RunNotes(
            questions_asked=questions_asked,
            answers=answers,
            postings_analyzed=total,
            assumptions=assumptions,
        ),
    )
    return ground_report_to_analysis(
        report,
        analysis_results=analysis_results,
        total_postings=total,
        postings=postings,
    )
