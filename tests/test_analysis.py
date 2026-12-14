"""Unit tests for demand, salary, skills, batching, confidence, and empty datasets."""

from __future__ import annotations

from statistics import median
from unittest.mock import MagicMock

from agent.schemas import (
    HiringOutlook,
    HiringRecommendations,
    MarketInsight,
    MarketReport,
    RunNotes,
    SalaryBandRecommendation,
)
from services.report_generator import (
    build_fallback_report,
    compute_confidence,
    determine_hiring_outlook,
    enforce_insight_confidence,
    ground_report_to_analysis,
)
from services.salary_analysis import analyze_demand, analyze_salaries
from services.skills_analysis import (
    BatchSkillExtraction,
    PostingSkillsItem,
    analyze_skills,
    normalize_skill_name,
)


def test_salary_calculations_and_percentiles() -> None:
    """Verify min, max, median, p25, p75, and disclosure percentage on annual salaries."""
    postings = [
        {"job_id": "1", "salary_min": 100000, "salary_max": 120000, "currency": "USD"},
        {"job_id": "2", "salary_min": 120000, "salary_max": 140000, "currency": "USD"},
        {"job_id": "3", "salary_min": 140000, "salary_max": 160000, "currency": "USD"},
        {"job_id": "4", "salary_min": 160000, "salary_max": 180000, "currency": "USD"},
        {"job_id": "5", "salary_min": None, "salary_max": None, "currency": None},
    ]
    res = analyze_salaries(postings, preferred_currency="USD")
    assert res["currency"] == "USD"
    assert res["postings_with_salary"] == 4
    assert res["disclosed_percentage"] == 80.0
    assert res["salary_sufficient"] is True
    assert res["min_annual"] == 100000.0
    assert res["max_annual"] == 180000.0
    # Midpoints are [110k, 130k, 150k, 170k] -> median = 140k
    assert res["median_annual"] == 140000.0
    assert res["p25_annual"] == 125000.0
    assert res["p75_annual"] == 155000.0


def test_missing_and_zero_salaries_never_treated_as_zero() -> None:
    """Verify missing or zero salaries are excluded and never pull min_annual to 0."""
    postings = [
        {"job_id": "1", "salary_min": None, "salary_max": None, "currency": None},
        {"job_id": "2", "salary_min": 0, "salary_max": 0, "currency": "USD"},
        {"job_id": "3", "salary_min": 120000, "salary_max": 140000, "currency": "USD"},
    ]
    res = analyze_salaries(postings, preferred_currency="USD")
    assert res["postings_with_salary"] == 1
    assert res["min_annual"] == 120000.0
    assert res["salary_sufficient"] is False


def test_salary_period_conversions_and_unsupported_exclusion() -> None:
    """Verify hourly/monthly salaries convert to annual and unsupported periods are excluded."""
    postings = [
        {"job_id": "1", "salary_min": 50, "salary_max": 60, "salary_period": "hourly", "currency": "USD"},
        {"job_id": "2", "salary_min": 10000, "salary_max": 10000, "salary_period": "monthly", "currency": "USD"},
        {"job_id": "3", "salary_min": 500, "salary_max": 500, "salary_period": "milestone", "currency": "USD"},
    ]
    res = analyze_salaries(postings, preferred_currency="USD")
    # 50*2080 = 104,000; 60*2080 = 124,800 (mid 114,400); 10,000*12 = 120,000; milestone excluded
    assert res["postings_with_salary"] == 2
    assert res["min_annual"] == 104000.0
    assert res["max_annual"] == 124800.0
    assert any("hourly" in a for a in res["assumptions"])
    assert any("unsupported salary periods" in a for a in res["assumptions"])


def test_skill_normalization_and_duplicate_counting_per_posting() -> None:
    """Verify Postgres/PostgreSQL merge, repeated skills count once per posting, and IDs are preserved."""
    assert normalize_skill_name("Postgres") == "PostgreSQL"
    assert normalize_skill_name("k8s") == "Kubernetes"

    postings = [
        {
            "job_id": "p1",
            "title": "Python Engineer",
            "description": "Must know Python, python, Postgres, PostgreSQL, k8s, and Communication.",
        },
        {
            "job_id": "p2",
            "title": "Data Engineer",
            "description": "Requires PostgreSQL, SQL, and Leadership.",
        },
    ]
    res = analyze_skills(postings)
    by_skill = {item["skill"]: item for item in res["top_skills"]}

    assert by_skill["PostgreSQL"]["posting_count"] == 2
    assert by_skill["PostgreSQL"]["posting_ids"] == ["p1", "p2"]
    assert by_skill["Python"]["posting_count"] == 1
    assert by_skill["Python"]["posting_ids"] == ["p1"]
    assert by_skill["Kubernetes"]["posting_count"] == 1
    assert by_skill["Communication"]["posting_count"] == 1
    assert by_skill["Leadership"]["posting_count"] == 1


def test_llm_assisted_skill_extraction_merges_with_taxonomy() -> None:
    """Verify LLM-discovered skills normalize and merge without double counting."""
    mock_llm = MagicMock()
    structured = MagicMock()
    structured.invoke.return_value = BatchSkillExtraction(
        items=[
            PostingSkillsItem(job_id="p1", skills=["postgres", "GraphQL", "python"]),
        ]
    )
    mock_llm.with_structured_output.return_value = structured

    postings = [
        {"job_id": "p1", "title": "Backend Dev", "description": "Python and Postgres APIs."}
    ]
    res = analyze_skills(postings, llm=mock_llm)
    by_skill = {item["skill"]: item for item in res["top_skills"]}

    # Python & PostgreSQL found by both regex and LLM -> still counted once for p1
    assert by_skill["Python"]["posting_count"] == 1
    assert by_skill["PostgreSQL"]["posting_count"] == 1
    assert by_skill["GraphQL"]["posting_count"] == 1


def test_batch_merging_over_200_postings_reconciles_accurately() -> None:
    """Verify >200 postings batching reconciles exact salary median and unique skill IDs."""
    # 250 postings: first 200 have salary 100k, last 50 have salary 200k.
    # Averaging batch medians would give (100k*4 + 200k)/5 = 120k (WRONG).
    # True median of 250 observations (200 at 100k, 50 at 200k) is 100k!
    postings = []
    for i in range(250):
        sal = 100000.0 if i < 200 else 200000.0
        postings.append(
            {
                "job_id": f"batch-{i}",
                "title": "Software Engineer",
                "company": f"Corp {i % 10}",
                "description": "Python and Docker required.",
                "salary_min": sal,
                "salary_max": sal,
                "currency": "USD",
            }
        )

    sal_res = analyze_salaries(postings, preferred_currency="USD", batch_size=50)
    assert sal_res["batches_processed"] == 5
    assert sal_res["postings_with_salary"] == 250
    assert sal_res["median_annual"] == median([100000.0] * 200 + [200000.0] * 50)

    skill_res = analyze_skills(postings, batch_size=50)
    assert skill_res["batches_processed"] == 5
    by_skill = {item["skill"]: item for item in skill_res["top_skills"]}
    assert by_skill["Python"]["posting_count"] == 250
    assert len(by_skill["Python"]["posting_ids"]) == 250


def test_confidence_thresholds_and_enforcement() -> None:
    """Verify transparent confidence thresholds override inflated LLM confidence."""
    assert compute_confidence(18, 25) == "High"
    assert compute_confidence(7, 12) == "Medium"
    assert compute_confidence(3, 8) == "Low"
    assert compute_confidence(0, 20) == "Low"

    overconfident = MarketReport(
        summary="Test summary.",
        insights=[
            MarketInsight(
                finding="Only 3 postings mention Rust.",
                confidence="High",
                supporting_posting_count=3,
            )
        ],
        recommendations=HiringRecommendations(
            suggested_job_title="Rust Engineer",
            salary_band=SalaryBandRecommendation(note="Insufficient data"),
            top_skills=["Rust"],
        ),
        hiring_outlook=HiringOutlook(rating="Hard to fill", reason="Low volume."),
        run_notes=RunNotes(postings_analyzed=8),
    )
    enforced = enforce_insight_confidence(overconfident, total_postings=8)
    assert enforced.insights[0].confidence == "Low"


def test_empty_datasets_handled_cleanly() -> None:
    """Verify 0 postings do not crash demand, salary, skills, outlook, or fallback report."""
    demand = analyze_demand([])
    salary = analyze_salaries([])
    skills = analyze_skills([])
    outlook = determine_hiring_outlook(demand, salary)
    report = build_fallback_report(
        role="Data Scientist",
        location="Austin, TX",
        analysis_results={"demand": demand, "salary": salary, "skills": skills},
        questions_asked=[],
        answers={},
        assumptions=salary["assumptions"],
    )

    assert demand["total_postings"] == 0
    assert salary["min_annual"] is None
    assert skills["top_skills"] == []
    assert outlook.rating == "Hard to fill"
    assert "candidate supply" in outlook.reason.lower()
    assert report.run_notes.postings_analyzed == 0


def test_ground_report_to_analysis_filters_hallucinated_skills() -> None:
    """Verify ungrounded LLM top_skills are filtered to observed skills in analysis_results."""
    hallucinated = MarketReport(
        summary="Test summary.",
        insights=[
            MarketInsight(
                finding="SQL is demanded.",
                confidence="High",
                supporting_posting_count=20,
            )
        ],
        recommendations=HiringRecommendations(
            suggested_job_title="Software Engineer",
            salary_band=SalaryBandRecommendation(
                currency="USD", min_annual=120000.0, max_annual=150000.0, note="Observed"
            ),
            top_skills=["Software Engineering", "Technical Design"],
        ),
        hiring_outlook=HiringOutlook(rating="Competitive", reason="Active demand."),
        run_notes=RunNotes(postings_analyzed=20),
    )
    analysis = {
        "salary": {"salary_sufficient": True},
        "skills": {
            "top_skills": [
                {"skill": "Python", "posting_count": 15},
                {"skill": "SQL", "posting_count": 12},
            ]
        },
    }
    grounded = ground_report_to_analysis(hallucinated, analysis_results=analysis, total_postings=20)
    assert grounded.recommendations.top_skills == ["Python", "SQL"]
    assert "candidate supply" in grounded.hiring_outlook.reason.lower()


def test_ground_report_attaches_posting_ids_and_fixes_salary_band() -> None:
    """Verify ground_report_to_analysis attaches real posting_ids and corrects bad salary bands."""
    bad_report = MarketReport(
        summary="Test summary.",
        insights=[
            MarketInsight(
                finding="Python is the top requested skill.",
                confidence="High",
                supporting_posting_count=15,
            )
        ],
        recommendations=HiringRecommendations(
            suggested_job_title="Software Engineer",
            salary_band=SalaryBandRecommendation(
                currency="EUR",  # wrong currency vs observed USD
                min_annual=50000.0,
                max_annual=250000.0,
                note="LLM guess",
            ),
            top_skills=["Python"],
        ),
        hiring_outlook=HiringOutlook(rating="Competitive", reason="Active demand."),
        run_notes=RunNotes(postings_analyzed=20),
    )
    analysis = {
        "salary": {
            "salary_sufficient": True,
            "currency": "USD",
            "min_annual": 110000.0,
            "max_annual": 190000.0,
            "p25_annual": 130000.0,
            "p75_annual": 170000.0,
            "postings_with_salary": 12,
        },
        "skills": {
            "top_skills": [
                {"skill": "Python", "posting_count": 15, "posting_ids": ["job-101", "job-102"]},
            ]
        },
    }
    grounded = ground_report_to_analysis(bad_report, analysis_results=analysis, total_postings=20)
    assert grounded.insights[0].supporting_posting_ids == ["job-101", "job-102"]
    assert grounded.recommendations.salary_band.currency == "USD"
    assert grounded.recommendations.salary_band.min_annual == 130000.0
    assert grounded.recommendations.salary_band.max_annual == 170000.0
