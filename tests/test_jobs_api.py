"""Mocked unit tests for the Adzuna Jobs API client and LangChain @tool."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from config import Settings
from tools.jobs_api import (
    AdzunaClient,
    deduplicate_jobs,
    filter_relevant_jobs,
    normalize_adzuna_job,
    search_adzuna_jobs,
)


def _test_settings() -> Settings:
    return Settings(
        openai_api_key="test-openai-key",
        openai_model="gpt-4o-mini",
        adzuna_app_id="test-app-id",
        adzuna_app_key="test-app-key",
        log_level="INFO",
        api_timeout_seconds=5,
    )


def _mock_response(status_code: int, payload: dict | None = None, text: str = "") -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    if payload is not None:
        resp.json.return_value = payload
    else:
        resp.json.side_effect = ValueError("No JSON")
    return resp


def test_normalize_adzuna_job_handles_complete_and_missing_fields() -> None:
    """Verify Adzuna raw postings normalize cleanly without inventing missing values."""
    full_raw = {
        "id": "12345",
        "title": "Senior Python Engineer",
        "description": "Build APIs with Python and PostgreSQL.",
        "created": "2026-12-01T10:00:00Z",
        "redirect_url": "https://www.adzuna.com/details/12345",
        "salary_min": 140000,
        "salary_max": 175000,
        "salary_is_predicted": "0",
        "contract_type": "permanent",
        "company": {"display_name": "Acme Tech"},
        "location": {
            "display_name": "Austin, Travis County",
            "area": ["US", "Texas", "Travis County", "Austin"],
        },
    }
    normalized = normalize_adzuna_job(full_raw, "us")
    assert normalized["job_id"] == "12345"
    assert normalized["company"] == "Acme Tech"
    assert normalized["location"] == "Austin, Travis County"
    assert normalized["salary_min"] == 140000.0
    assert normalized["salary_max"] == 175000.0
    assert normalized["salary_is_predicted"] is False
    assert normalized["currency"] == "USD"

    minimal_raw = {"title": "Python Developer"}
    minimal = normalize_adzuna_job(minimal_raw, "gb")
    assert minimal["job_id"].startswith("fallback-")
    assert minimal["company"] is None
    assert minimal["salary_min"] is None
    assert minimal["currency"] is None


def test_deduplicate_jobs_by_id_and_fallback() -> None:
    """Verify duplicate IDs and fallback fingerprints are removed."""
    jobs = [
        {"job_id": "1", "has_api_id": True, "title": "Python Dev", "company": "A", "location": "Austin"},
        {"job_id": "1", "has_api_id": True, "title": "Python Dev", "company": "A", "location": "Austin"},
        {"job_id": "fallback-x", "has_api_id": False, "title": "Data Eng", "company": "B", "location": "NYC"},
        {"job_id": "fallback-y", "has_api_id": False, "title": "Data Eng", "company": "B", "location": "NYC"},
    ]
    deduped = deduplicate_jobs(jobs)
    assert len(deduped) == 2
    assert deduped[0]["job_id"] == "1"
    assert deduped[1]["title"] == "Data Eng"


def test_filter_relevant_jobs_drops_irrelevant_postings() -> None:
    """Verify role and location filtering removes unrelated listings."""
    jobs = [
        {
            "title": "Senior Python Backend Engineer",
            "description": "FastAPI, PostgreSQL, AWS",
            "location": "Austin, TX",
            "location_area": ["US", "Texas", "Austin"],
        },
        {
            "title": "Warehouse Forklift Operator",
            "description": "Night shift logistics",
            "location": "Austin, TX",
            "location_area": ["US", "Texas", "Austin"],
        },
        {
            "title": "Senior Python Engineer",
            "description": "Backend services",
            "location": "Miami, FL",
            "location_area": ["US", "Florida", "Miami"],
        },
    ]
    filtered = filter_relevant_jobs(jobs, role="Python Engineer", location="Austin, TX")
    assert len(filtered) == 1
    assert filtered[0]["title"] == "Senior Python Backend Engineer"


def test_client_pagination_and_max_postings() -> None:
    """Verify multi-page fetching stops at max_postings."""
    session = MagicMock(spec=requests.Session)
    page_1 = {
        "count": 4,
        "results": [
            {"id": "1", "title": "Python Engineer", "location": {"display_name": "Austin", "area": ["US", "Austin"]}},
            {"id": "2", "title": "Python Developer", "location": {"display_name": "Austin", "area": ["US", "Austin"]}},
        ],
    }
    page_2 = {
        "count": 4,
        "results": [
            {"id": "3", "title": "Backend Python Engineer", "location": {"display_name": "Austin", "area": ["US", "Austin"]}},
            {"id": "4", "title": "Python API Engineer", "location": {"display_name": "Austin", "area": ["US", "Austin"]}},
        ],
    }
    session.get.side_effect = [_mock_response(200, page_1), _mock_response(200, page_2)]

    client = AdzunaClient(settings=_test_settings(), session=session, backoff_seconds=0.1)
    result = client.search_jobs(
        role="Python Engineer",
        location="Austin",
        country_code="us",
        max_postings=3,
        results_per_page=2,
    )
    assert result["status"] == "ok"
    assert result["pages_fetched"] == 2
    assert result["raw_count"] == 3
    assert result["filtered_count"] == 3


def test_client_retries_on_rate_limit_then_succeeds() -> None:
    """Verify transient 429 rate-limit responses trigger retries."""
    session = MagicMock(spec=requests.Session)
    success_payload = {
        "count": 1,
        "results": [
            {"id": "99", "title": "Python Engineer", "location": {"display_name": "London", "area": ["UK", "London"]}}
        ],
    }
    session.get.side_effect = [
        _mock_response(429, text="Rate limit exceeded"),
        _mock_response(200, success_payload),
    ]

    with patch("tools.jobs_api.time.sleep", return_value=None):
        client = AdzunaClient(settings=_test_settings(), session=session, max_retries=2, backoff_seconds=0.1)
        result = client.search_jobs(role="Python Engineer", location="London", country_code="gb")

    assert result["status"] == "ok"
    assert result["filtered_count"] == 1
    assert session.get.call_count == 2


def test_client_handles_auth_error_without_retrying() -> None:
    """Verify HTTP 401 returns structured error immediately without retrying."""
    session = MagicMock(spec=requests.Session)
    session.get.return_value = _mock_response(401, text="Unauthorized")

    client = AdzunaClient(settings=_test_settings(), session=session, max_retries=2)
    result = client.search_jobs(role="Python Engineer", location="Austin", country_code="us")

    assert result["status"] == "error"
    assert "401" in result["error"]
    assert session.get.call_count == 1


def test_client_handles_empty_results() -> None:
    """Verify empty Adzuna responses return status='empty' cleanly."""
    session = MagicMock(spec=requests.Session)
    session.get.return_value = _mock_response(200, {"count": 0, "results": []})

    client = AdzunaClient(settings=_test_settings(), session=session)
    result = client.search_jobs(role="Quantum Cobol Architect", location="Austin", country_code="us")

    assert result["status"] == "empty"
    assert result["jobs"] == []
    assert result["error"] is None


def test_langchain_tool_definition_and_invocation() -> None:
    """Verify @tool exposes expected name, schema, and invokes AdzunaClient."""
    assert search_adzuna_jobs.name == "search_adzuna_jobs"
    mock_result = {
        "status": "ok",
        "country_code": "us",
        "total_api_count": 1,
        "pages_fetched": 1,
        "raw_count": 1,
        "deduped_count": 1,
        "filtered_count": 1,
        "jobs": [{"job_id": "1", "title": "Python Engineer"}],
        "error": None,
    }
    with patch("tools.jobs_api.AdzunaClient.search_jobs", return_value=mock_result) as mock_search:
        output = search_adzuna_jobs.invoke({"role": "Python Engineer", "location": "Austin", "country_code": "us"})

    assert output["status"] == "ok"
    assert len(output["jobs"]) == 1
    mock_search.assert_called_once()


def test_normalize_adzuna_job_infers_hourly_and_monthly_salary_periods() -> None:
    """Verify explicit hourly/monthly text cues with matching magnitude set salary_period."""
    hourly_job = normalize_adzuna_job(
        {
            "id": "hr-1",
            "title": "Contract Data Analyst ($55/hr)",
            "description": "6-month contract paying $55 per hour.",
            "salary_min": 50,
            "salary_max": 60,
        },
        "us",
    )
    assert hourly_job["salary_period"] == "hourly"

    annual_job = normalize_adzuna_job(
        {
            "id": "ann-1",
            "title": "Senior Data Analyst",
            "description": "Monitors hourly dashboards and ETL SLAs.",
            "salary_min": 120000,
            "salary_max": 140000,
        },
        "us",
    )
    assert annual_job["salary_period"] == "annual"
