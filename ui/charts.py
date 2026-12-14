"""Interactive Plotly visualization builders styled for the dark midnight-indigo SaaS theme."""

from __future__ import annotations

from typing import Any, Optional

import plotly.graph_objects as go

PALETTE = {
    "pink": "#EC4899",
    "violet": "#8B5CF6",
    "purple": "#A855F7",
    "cyan": "#22D3EE",
    "indigo": "#6366F1",
    "slate": "#64748B",
    "card_bg": "#16113A",
    "grid": "rgba(139, 92, 246, 0.14)",
    "text": "#FFFFFF",
    "muted": "#A5A1C2",
}


def _apply_dark_layout(fig: go.Figure, title: str, height: int = 340) -> go.Figure:
    """Apply consistent midnight-indigo background, typography, and hover styling to a Plotly figure."""
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=PALETTE["text"]), x=0.0, xanchor="left"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif",
            color=PALETTE["muted"],
            size=12,
        ),
        height=height,
        margin=dict(l=16, r=22, t=48, b=24),
        hoverlabel=dict(bgcolor="#0C0A24", font_color="#FFFFFF", bordercolor="#EC4899"),
    )
    return fig


def build_salary_histogram(midpoints: list[float], currency: Optional[str]) -> Optional[go.Figure]:
    """Build a dark-themed salary distribution histogram from observed salary midpoints."""
    if not midpoints:
        return None
    curr = currency or ""
    fig = go.Figure(
        go.Histogram(
            x=midpoints,
            nbinsx=min(12, max(5, len(midpoints) // 2)),
            marker=dict(
                color=PALETTE["pink"],
                line=dict(color="#16113A", width=1.5),
            ),
            hovertemplate="<b>Salary Bucket:</b> %{x}<br><b>Postings:</b> %{y}<extra></extra>",
        )
    )
    _apply_dark_layout(fig, f"Salary Distribution ({curr or 'Native'})")
    fig.update_xaxes(title_text=f"Annualized Salary ({curr})" if curr else "Salary", gridcolor=PALETTE["grid"])
    fig.update_yaxes(title_text="Posting Count", gridcolor=PALETTE["grid"], dtick=1)
    return fig


def build_salary_band_chart(salary: dict[str, Any]) -> Optional[go.Figure]:
    """Build a glowing area/bar salary benchmark comparison chart (Min, P25, Median, P75, Max)."""
    curr = salary.get("currency")
    if not curr or salary.get("postings_with_salary", 0) == 0:
        return None

    labels = ["Min", "25th Pct", "Median", "75th Pct", "Max"]
    values = [
        salary.get("min_annual"),
        salary.get("p25_annual"),
        salary.get("median_annual"),
        salary.get("p75_annual"),
        salary.get("max_annual"),
    ]
    pairs = [(lbl, val) for lbl, val in zip(labels, values) if val is not None]
    if not pairs:
        return None

    bar_colors = [
        PALETTE["violet"],
        PALETTE["purple"],
        PALETTE["pink"],
        PALETTE["cyan"],
        PALETTE["indigo"],
    ]
    fig = go.Figure(
        go.Bar(
            x=[p[0] for p in pairs],
            y=[p[1] for p in pairs],
            marker=dict(color=bar_colors[: len(pairs)], cornerradius=8),
            text=[f"{curr} {p[1]:,.0f}" for p in pairs],
            textposition="outside",
            textfont=dict(color="#E2E8F0"),
            hovertemplate=f"<b>%{{x}}</b><br>{curr} %{{y:,.0f}}<extra></extra>",
        )
    )
    _apply_dark_layout(fig, f"Annual Compensation Benchmarks ({curr})")
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(title_text=f"Annual Salary ({curr})", gridcolor=PALETTE["grid"])
    return fig


def build_skills_bar_chart(top_skills: list[dict[str, Any]], limit: int = 12) -> Optional[go.Figure]:
    """Build a neon horizontal bar chart of most demanded skills."""
    if not top_skills:
        return None
    ordered = list(reversed(top_skills[:limit]))
    skills = [item["skill"] for item in ordered]
    counts = [item["posting_count"] for item in ordered]
    pcts = [item["percentage"] for item in ordered]

    cycle = [PALETTE["pink"], PALETTE["violet"], PALETTE["cyan"], PALETTE["purple"]]
    bar_colors = [cycle[i % len(cycle)] for i in range(len(ordered))]

    fig = go.Figure(
        go.Bar(
            x=counts,
            y=skills,
            orientation="h",
            marker=dict(color=bar_colors, cornerradius=6),
            text=[f"{c} ({p}%)" for c, p in zip(counts, pcts)],
            textposition="outside",
            textfont=dict(color="#E2E8F0"),
            customdata=pcts,
            hovertemplate="<b>%{y}</b><br>Postings: %{x} (%{customdata}%)<extra></extra>",
        )
    )
    _apply_dark_layout(fig, "Most Demanded Skills", height=max(320, len(ordered) * 28 + 90))
    fig.update_xaxes(title_text="Posting Mentions", gridcolor=PALETTE["grid"])
    fig.update_yaxes(title_text="", showgrid=False)
    return fig


def build_skill_category_chart(category_counts: dict[str, int]) -> Optional[go.Figure]:
    """Build a neon pink/violet/cyan donut chart comparing skill categories."""
    non_zero = {k: v for k, v in category_counts.items() if v > 0}
    if not non_zero:
        return None
    fig = go.Figure(
        go.Pie(
            labels=list(non_zero.keys()),
            values=list(non_zero.values()),
            hole=0.62,
            marker=dict(
                colors=[PALETTE["pink"], PALETTE["cyan"], PALETTE["violet"]],
                line=dict(color="#16113A", width=2),
            ),
            textinfo="label+percent",
            textfont=dict(color="#FFFFFF"),
            hovertemplate="<b>%{label}</b><br>Total Mentions: %{value} (%{percent})<extra></extra>",
        )
    )
    _apply_dark_layout(fig, "Skill Category Distribution", height=320)
    return fig


def build_skill_combinations_chart(combos: list[dict[str, Any]]) -> Optional[go.Figure]:
    """Build a horizontal bar chart of top co-occurring skill combinations."""
    if not combos:
        return None
    ordered = list(reversed(combos))
    fig = go.Figure(
        go.Bar(
            x=[c["posting_count"] for c in ordered],
            y=[c["combination"] for c in ordered],
            orientation="h",
            marker=dict(color=PALETTE["cyan"], cornerradius=6),
            text=[str(c["posting_count"]) for c in ordered],
            textposition="outside",
            textfont=dict(color="#E2E8F0"),
            hovertemplate="<b>%{y}</b><br>Co-occurring Postings: %{x}<extra></extra>",
        )
    )
    _apply_dark_layout(fig, "Top Co-Occurring Skill Combinations", height=320)
    fig.update_xaxes(title_text="Postings Containing Both", gridcolor=PALETTE["grid"])
    fig.update_yaxes(showgrid=False)
    return fig


def build_recency_chart(recency: dict[str, int]) -> Optional[go.Figure]:
    """Build a smooth gradient area chart of job posting recency buckets."""
    buckets = [
        ("Last 7 Days", recency.get("last_7_days", 0)),
        ("8–30 Days", recency.get("last_30_days", 0)),
        ("> 30 Days", recency.get("older_than_30_days", 0)),
        ("Unknown Date", recency.get("unknown_date", 0)),
    ]
    if sum(v for _, v in buckets) == 0:
        return None
    fig = go.Figure(
        go.Scatter(
            x=[b[0] for b in buckets],
            y=[b[1] for b in buckets],
            mode="lines+markers+text",
            line=dict(color=PALETTE["cyan"], width=3, shape="spline"),
            marker=dict(color=PALETTE["pink"], size=9, line=dict(color="#FFFFFF", width=1.5)),
            fill="tozeroy",
            fillcolor="rgba(139, 92, 246, 0.25)",
            text=[str(b[1]) for b in buckets],
            textposition="top center",
            textfont=dict(color="#FFFFFF"),
            hovertemplate="<b>%{x}</b><br>Postings: %{y}<extra></extra>",
        )
    )
    _apply_dark_layout(fig, "Job Posting Recency Trend", height=330)
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(title_text="Postings", gridcolor=PALETTE["grid"])
    return fig


def build_employers_chart(top_employers: list[dict[str, Any]], limit: int = 10) -> Optional[go.Figure]:
    """Build a vibrant horizontal bar chart of top hiring employers."""
    if not top_employers:
        return None
    ordered = list(reversed(top_employers[:limit]))
    fig = go.Figure(
        go.Bar(
            x=[e["posting_count"] for e in ordered],
            y=[e["employer"] for e in ordered],
            orientation="h",
            marker=dict(color=PALETTE["purple"], cornerradius=6),
            text=[str(e["posting_count"]) for e in ordered],
            textposition="outside",
            textfont=dict(color="#E2E8F0"),
            hovertemplate="<b>%{y}</b><br>Active Postings: %{x}<extra></extra>",
        )
    )
    _apply_dark_layout(fig, "Top Hiring Companies", height=max(320, len(ordered) * 28 + 90))
    fig.update_xaxes(title_text="Posting Count", gridcolor=PALETTE["grid"], dtick=1)
    fig.update_yaxes(showgrid=False)
    return fig


def build_location_chart(locations: list[dict[str, Any]]) -> Optional[go.Figure]:
    """Build a horizontal bar chart of job postings by location."""
    if not locations:
        return None
    ordered = list(reversed(locations))
    fig = go.Figure(
        go.Bar(
            x=[loc["posting_count"] for loc in ordered],
            y=[loc["location"] for loc in ordered],
            orientation="h",
            marker=dict(color=PALETTE["pink"], cornerradius=6),
            text=[str(loc["posting_count"]) for loc in ordered],
            textposition="outside",
            textfont=dict(color="#E2E8F0"),
            hovertemplate="<b>%{y}</b><br>Postings: %{x}<extra></extra>",
        )
    )
    _apply_dark_layout(fig, "Posting Distribution by Location", height=max(300, len(ordered) * 28 + 90))
    fig.update_xaxes(title_text="Posting Count", gridcolor=PALETTE["grid"], dtick=1)
    fig.update_yaxes(showgrid=False)
    return fig
