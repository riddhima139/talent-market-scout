"""Pure UI formatting, filtering, and aggregation helpers (no business math duplication)."""

from __future__ import annotations

from collections import Counter
from itertools import combinations
from typing import Any, Optional

from services.skills_analysis import extract_skills_from_posting

NON_TECHNICAL_SKILLS = {
    "Communication",
    "Leadership",
    "Agile / Scrum",
    "Stakeholder Management",
    "Problem Solving",
    "Project Management",
}


def classify_skill_category(skill_name: str) -> str:
    """Classify a canonical skill as Technical or Non-Technical."""
    return "Non-Technical" if skill_name in NON_TECHNICAL_SKILLS else "Technical"


def format_salary_display(job: dict[str, Any]) -> str:
    """Format a job posting's salary range cleanly without inventing missing values."""
    s_min = job.get("salary_min")
    s_max = job.get("salary_max")
    curr = job.get("currency") or ""
    if s_min is None and s_max is None:
        return "Not disclosed"
    if (s_min is not None and float(s_min) <= 0) and (s_max is not None and float(s_max) <= 0):
        return "Not disclosed"

    predicted_tag = " (est.)" if job.get("salary_is_predicted") is True else ""
    if s_min is not None and s_max is not None:
        if float(s_min) == float(s_max):
            return f"{curr} {float(s_min):,.0f}{predicted_tag}".strip()
        return f"{curr} {float(s_min):,.0f} – {float(s_max):,.0f}{predicted_tag}".strip()
    val = float(s_min if s_min is not None else s_max)
    return f"{curr} {val:,.0f}{predicted_tag}".strip()


def extract_posting_salary_midpoints(
    postings: list[dict[str, Any]],
    currency_filter: Optional[str] = None,
) -> list[float]:
    """Return list of positive salary midpoints from postings for histogram plotting."""
    mids: list[float] = []
    for job in postings:
        curr = job.get("currency")
        if currency_filter and currency_filter != "All" and curr != currency_filter:
            continue
        s_min = job.get("salary_min")
        s_max = job.get("salary_max")
        lo = float(s_min) if s_min is not None and float(s_min) > 0 else None
        hi = float(s_max) if s_max is not None and float(s_max) > 0 else None
        if lo is not None and hi is not None:
            mids.append((lo + hi) / 2.0)
        elif lo is not None:
            mids.append(lo)
        elif hi is not None:
            mids.append(hi)
    return mids


def compute_skill_combinations(
    top_skills: list[dict[str, Any]],
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Compute top co-occurring skill pairs using source posting_ids."""
    skill_sets = [
        (item["skill"], set(item.get("posting_ids") or []))
        for item in top_skills
        if item.get("posting_ids")
    ]
    pairs: list[dict[str, Any]] = []
    for (s1, ids1), (s2, ids2) in combinations(skill_sets, 2):
        overlap = len(ids1 & ids2)
        if overlap > 0:
            pairs.append({"combination": f"{s1} + {s2}", "posting_count": overlap})
    pairs.sort(key=lambda x: (-x["posting_count"], x["combination"]))
    return pairs[:limit]


def compute_location_distribution(postings: list[dict[str, Any]], limit: int = 10) -> list[dict[str, Any]]:
    """Aggregate posting counts by reported location."""
    counts: Counter[str] = Counter()
    for job in postings:
        loc = (job.get("location") or "Unspecified").strip()
        counts[loc] += 1
    return [{"location": loc, "posting_count": cnt} for loc, cnt in counts.most_common(limit)]


def enrich_postings_with_skills(postings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach extracted canonical skills list to each posting for explorer & filtering."""
    enriched: list[dict[str, Any]] = []
    for job in postings:
        skills = sorted(extract_skills_from_posting(job))
        enriched.append({**job, "_skills": skills})
    return enriched
