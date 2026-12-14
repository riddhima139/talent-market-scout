"""Pydantic models for structured LLM outputs and final market reports."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

ConfidenceLevel = Literal["High", "Medium", "Low"]
HiringOutlookLabel = Literal["Favourable", "Competitive", "Hard to fill"]


class ClarificationAssessment(BaseModel):
    """Structured assessment of whether a hiring request needs clarification."""

    clarification_required: bool = Field(
        description="True if key hiring parameters are ambiguous or missing."
    )
    questions: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="1 to 3 concise clarifying questions when clarification_required is True.",
    )
    reasoning: str = Field(
        description="Brief explanation of why the request is clear or ambiguous."
    )


class SearchPlan(BaseModel):
    """Structured plan for querying the Adzuna Jobs API."""

    country_code: str = Field(
        description="Two-letter Adzuna country code (e.g., 'us', 'gb', 'in', 'ca')."
    )

    @field_validator("country_code")
    @classmethod
    def _normalize_country_code(cls, value: str) -> str:
        return value.strip().lower()
    keywords: str = Field(description="Primary job search keywords.")
    title_variations: list[str] = Field(
        default_factory=list,
        description="Alternative job title variations to broaden search if needed.",
    )
    location_query: str = Field(
        default="",
        description="City, state, or region filter for Adzuna.",
    )
    target_postings: int = Field(
        default=30,
        ge=5,
        le=250,
        description="Target number of postings to collect.",
    )
    max_pages: int = Field(
        default=3,
        ge=1,
        le=5,
        description="Number of result pages to fetch per search.",
    )
    experience_filter: Optional[str] = Field(
        default=None,
        description="Experience/seniority hint applied to search queries.",
    )
    work_mode_filter: Optional[str] = Field(
        default=None,
        description="Work mode filter (remote, hybrid, on-site) if applicable.",
    )
    notes: list[str] = Field(
        default_factory=list,
        description="Assumptions or adjustments applied to the search plan.",
    )


class MarketInsight(BaseModel):
    """A single evidence-backed insight in the final Talent Market Brief."""

    finding: str = Field(description="Clear, factual statement about the talent market.")
    confidence: ConfidenceLevel = Field(
        description="Confidence level: High, Medium, or Low."
    )
    supporting_posting_count: int = Field(
        ge=0,
        description="Number of analyzed job postings supporting this finding.",
    )
    supporting_posting_ids: list[str] = Field(
        default_factory=list,
        description="Sample Adzuna posting IDs directly backing this finding.",
    )
    evidence: str = Field(
        default="",
        description="Explanation or data evidence supporting this finding.",
    )


class SalaryBandRecommendation(BaseModel):
    """Recommended annual compensation band grounded in observed postings."""

    currency: Optional[str] = Field(
        default=None,
        description="ISO currency code if observed, or None if salary data is unavailable.",
    )
    min_annual: Optional[float] = Field(
        default=None,
        ge=0,
        description="Recommended minimum annual salary, or None if unavailable.",
    )
    max_annual: Optional[float] = Field(
        default=None,
        ge=0,
        description="Recommended maximum annual salary, or None if unavailable.",
    )
    note: str = Field(
        description="Context explaining the salary band or why data is unavailable."
    )

    @model_validator(mode="after")
    def _validate_band_consistency(self) -> "SalaryBandRecommendation":
        if self.currency:
            self.currency = self.currency.strip().upper()
        if self.min_annual is not None and self.max_annual is not None and self.min_annual > self.max_annual:
            self.min_annual, self.max_annual = self.max_annual, self.min_annual
        return self


class HiringRecommendations(BaseModel):
    """Actionable hiring recommendations for the recruiter or hiring manager."""

    suggested_job_title: str = Field(
        description="Recommended market-aligned job title."
    )
    salary_band: SalaryBandRecommendation = Field(
        description="Recommended annual salary band."
    )
    top_skills: list[str] = Field(
        default_factory=list,
        description="Most demanded skills to prioritize in the job description.",
    )


class HiringOutlook(BaseModel):
    """Overall market difficulty assessment."""

    rating: HiringOutlookLabel = Field(
        description="Exactly one of: Favourable, Competitive, or Hard to fill."
    )
    reason: str = Field(
        description="Evidence-backed justification for the hiring outlook rating."
    )


class RunNotes(BaseModel):
    """Execution metadata and transparency notes for the report."""

    questions_asked: list[str] = Field(default_factory=list)
    answers: dict[str, str] = Field(default_factory=dict)
    postings_analyzed: int = Field(ge=0)
    assumptions: list[str] = Field(default_factory=list)


class MarketReport(BaseModel):
    """Complete structured Talent Market Brief."""

    summary: str = Field(
        description="2-3 sentence executive summary of the talent market."
    )
    insights: list[MarketInsight] = Field(
        default_factory=list,
        description="Evidence-backed market insights.",
    )
    recommendations: HiringRecommendations
    hiring_outlook: HiringOutlook
    run_notes: RunNotes
