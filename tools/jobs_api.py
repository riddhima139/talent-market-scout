"""Adzuna Jobs API client, normalization, deduplication, filtering, and LangChain @tool."""

from __future__ import annotations

import hashlib
import re
import time
from typing import Any, Optional

import requests
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from config import Settings, get_logger, load_settings

logger = get_logger(__name__)

ADZUNA_BASE_URL = "https://api.adzuna.com/v1/api/jobs"

# Adzuna returns salaries in the local currency of the country endpoint.
COUNTRY_CURRENCY_MAP: dict[str, str] = {
    "us": "USD",
    "gb": "GBP",
    "in": "INR",
    "ca": "CAD",
    "au": "AUD",
    "nz": "NZD",
    "sg": "SGD",
    "ch": "CHF",
    "de": "EUR",
    "fr": "EUR",
    "nl": "EUR",
    "at": "EUR",
    "be": "EUR",
    "es": "EUR",
    "it": "EUR",
    "pl": "PLN",
    "br": "BRL",
    "mx": "MXN",
    "za": "ZAR",
}

SUPPORTED_COUNTRIES = set(COUNTRY_CURRENCY_MAP.keys())

_STOPWORDS = {
    "a",
    "an",
    "the",
    "and",
    "or",
    "of",
    "in",
    "for",
    "to",
    "with",
    "at",
    "on",
    "by",
    "remote",
    "hybrid",
    "onsite",
    "on-site",
}

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class AdzunaAPIError(Exception):
    """Raised when the Adzuna API returns an unrecoverable error."""


class AdzunaSearchInput(BaseModel):
    """Input schema for the LangChain Adzuna job search tool."""

    role: str = Field(description="Target job role or title, e.g. 'Backend Python Engineer'.")
    location: str = Field(
        default="",
        description="City, state, or region within the country, e.g. 'Austin, TX' or 'London'.",
    )
    country_code: str = Field(
        default="us",
        description="Two-letter Adzuna country code (e.g., 'us', 'gb', 'in', 'ca', 'au', 'de').",
    )
    page: int = Field(
        default=1,
        ge=1,
        description="Starting result page number (1-indexed).",
    )
    max_postings: int = Field(
        default=50,
        ge=1,
        le=250,
        description="Maximum number of raw postings to fetch across paginated requests.",
    )
    results_per_page: int = Field(
        default=25,
        ge=1,
        le=50,
        description="Number of postings requested per API page (1-50).",
    )
    what_exclude: Optional[str] = Field(
        default=None,
        description="Space-separated keywords to exclude from results.",
    )
    salary_min: Optional[int] = Field(
        default=None,
        ge=0,
        description="Optional minimum annual salary filter in the country's currency.",
    )
    salary_max: Optional[int] = Field(
        default=None,
        ge=0,
        description="Optional maximum annual salary filter in the country's currency.",
    )
    full_time: Optional[bool] = Field(
        default=None,
        description="If True, filter for full-time roles.",
    )
    contract: Optional[bool] = Field(
        default=None,
        description="If True, filter for contract roles.",
    )
    permanent: Optional[bool] = Field(
        default=None,
        description="If True, filter for permanent roles.",
    )
    sort_by: Optional[str] = Field(
        default=None,
        description="Optional sort order supported by Adzuna (e.g., 'date', 'salary', 'relevance').",
    )
    apply_relevance_filter: bool = Field(
        default=True,
        description="Whether to filter out postings that do not match role/location.",
    )


def _clean_text(value: Any) -> str:
    """Safely convert any value to a stripped string."""
    if value is None:
        return ""
    return str(value).strip()


def _parse_float(value: Any) -> Optional[float]:
    """Safely parse a numeric value to float, returning None if missing/invalid."""
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = float(value)
        return parsed if parsed >= 0 else None
    except (TypeError, ValueError):
        return None


def _parse_predicted_flag(value: Any) -> Optional[bool]:
    """Parse Adzuna's salary_is_predicted field (0/1 or '0'/'1') into bool or None."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"1", "true"}:
        return True
    if text in {"0", "false"}:
        return False
    return None


def _fallback_job_id(title: str, company: Optional[str], location: Optional[str], url: Optional[str]) -> str:
    """Create a deterministic fallback ID when Adzuna does not provide an ID."""
    seed = "|".join(
        [
            title.lower().strip(),
            (company or "").lower().strip(),
            (location or "").lower().strip(),
            (url or "").lower().strip(),
        ]
    )
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]
    return f"fallback-{digest}"


def _infer_salary_period(
    raw_job: dict[str, Any],
    title: str,
    description: str,
    salary_min: Optional[float],
    salary_max: Optional[float],
    currency: Optional[str],
) -> Optional[str]:
    """Resolve salary period from explicit API field or magnitude-guarded text cues."""
    explicit = _clean_text(raw_job.get("salary_period")).lower()
    if explicit:
        return explicit

    values = [v for v in (salary_min, salary_max) if v is not None and v > 0]
    if not values:
        return None

    upper = max(values)
    text = f"{title} {description}".lower()
    low_unit_currencies = {"USD", "GBP", "EUR", "CAD", "AUD", "NZD", "SGD", "CHF"}

    if currency in low_unit_currencies or currency is None:
        if upper <= 500 and re.search(r"(?:\bper\s*hour\b|/\s*hr\b|/\s*hour\b|\bhourly\b)", text):
            return "hourly"
        if upper <= 3000 and re.search(r"(?:\bper\s*day\b|/\s*day\b|\bdaily\s*rate\b)", text):
            return "daily"
        if upper <= 25000 and re.search(r"(?:\bper\s*month\b|/\s*mo(?:nth)?\b|\bmonthly\b)", text):
            return "monthly"
    elif currency == "INR":
        if upper <= 400000 and re.search(r"(?:\bper\s*month\b|/\s*mo(?:nth)?\b|\bmonthly\b)", text):
            return "monthly"

    return "annual"


def normalize_adzuna_job(raw_job: dict[str, Any], country_code: str) -> dict[str, Any]:
    """Normalize a raw Adzuna job object into the internal Talent Market Scout schema."""
    company_obj = raw_job.get("company")
    company_name: Optional[str] = None
    if isinstance(company_obj, dict):
        name = _clean_text(company_obj.get("display_name"))
        company_name = name or None

    location_obj = raw_job.get("location")
    location_name: Optional[str] = None
    location_area: list[str] = []
    if isinstance(location_obj, dict):
        loc_display = _clean_text(location_obj.get("display_name"))
        location_name = loc_display or None
        raw_area = location_obj.get("area")
        if isinstance(raw_area, list):
            location_area = [_clean_text(item) for item in raw_area if _clean_text(item)]

    title = _clean_text(raw_job.get("title")) or "Untitled Role"
    description = _clean_text(raw_job.get("description"))
    job_url = _clean_text(raw_job.get("redirect_url")) or None
    raw_id = _clean_text(raw_job.get("id"))
    job_id = raw_id if raw_id else _fallback_job_id(title, company_name, location_name, job_url)

    salary_min = _parse_float(raw_job.get("salary_min"))
    salary_max = _parse_float(raw_job.get("salary_max"))
    salary_is_predicted = _parse_predicted_flag(raw_job.get("salary_is_predicted"))

    # Only assign currency when either salary bound is present and country currency is known.
    currency: Optional[str] = None
    if salary_min is not None or salary_max is not None:
        currency = COUNTRY_CURRENCY_MAP.get(country_code.lower())

    salary_period = _infer_salary_period(
        raw_job=raw_job,
        title=title,
        description=description,
        salary_min=salary_min,
        salary_max=salary_max,
        currency=currency,
    )

    return {
        "job_id": job_id,
        "has_api_id": bool(raw_id),
        "title": title,
        "company": company_name,
        "location": location_name,
        "location_area": location_area,
        "description": description,
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_period": salary_period,
        "salary_is_predicted": salary_is_predicted,
        "currency": currency,
        "posted_at": _clean_text(raw_job.get("created")) or None,
        "job_url": job_url,
        "contract_type": _clean_text(raw_job.get("contract_type")) or None,
        "country_code": country_code.lower(),
    }


def deduplicate_jobs(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove duplicate postings using stable job IDs and a normalized content fallback."""
    seen_ids: set[str] = set()
    seen_fingerprints: set[tuple[str, str, str]] = set()
    unique_jobs: list[dict[str, Any]] = []

    for job in jobs:
        job_id = _clean_text(job.get("job_id"))
        fingerprint = (
            _clean_text(job.get("title")).lower(),
            _clean_text(job.get("company")).lower(),
            _clean_text(job.get("location")).lower(),
        )

        if job.get("has_api_id") and job_id in seen_ids:
            continue
        if fingerprint != ("", "", "") and fingerprint in seen_fingerprints:
            continue
        if job_id in seen_ids:
            continue

        if job_id:
            seen_ids.add(job_id)
        if fingerprint != ("", "", ""):
            seen_fingerprints.add(fingerprint)
        unique_jobs.append(job)

    return unique_jobs


def _tokenize(text: str) -> list[str]:
    """Extract lowercase alphanumeric tokens excluding generic stopwords."""
    tokens = re.findall(r"[a-z0-9\+\#\.]+", text.lower())
    return [tok for tok in tokens if tok not in _STOPWORDS and len(tok) > 1]


def filter_relevant_jobs(
    jobs: list[dict[str, Any]],
    role: str,
    location: str = "",
) -> list[dict[str, Any]]:
    """Filter out postings that are clearly irrelevant to the requested role or location."""
    role_tokens = _tokenize(role)
    location_clean = location.strip().lower()
    location_tokens = [
        tok for tok in re.split(r"[\s,;/]+", location_clean) if tok and tok not in _STOPWORDS and len(tok) > 1
    ]
    skip_location_filter = not location_tokens or location_clean in {"remote", "anywhere", "any", "global"}

    filtered: list[dict[str, Any]] = []
    for job in jobs:
        title_text = _clean_text(job.get("title")).lower()
        desc_text = _clean_text(job.get("description")).lower()
        combined_role_text = f"{title_text} {desc_text}"

        # Role relevance: require at least one meaningful role token in title or >=2 in combined text.
        if role_tokens:
            title_hits = sum(1 for tok in role_tokens if tok in title_text)
            combined_hits = sum(1 for tok in role_tokens if tok in combined_role_text)
            if title_hits == 0 and combined_hits < min(2, len(role_tokens)):
                continue

        # Location relevance: match against normalized location, area hierarchy, or title/desc.
        if not skip_location_filter:
            loc_str = _clean_text(job.get("location")).lower()
            area_str = " ".join(job.get("location_area") or []).lower()
            loc_haystack = f"{loc_str} {area_str} {title_text}"
            if not any(tok in loc_haystack for tok in location_tokens):
                # Allow explicit remote postings if location wasn't matched directly.
                if "remote" not in combined_role_text:
                    continue

        filtered.append(job)

    return filtered


class AdzunaClient:
    """HTTP client for the Adzuna Jobs Search API with timeouts and retry handling."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        session: Optional[requests.Session] = None,
        max_retries: int = 2,
        backoff_seconds: float = 1.0,
    ) -> None:
        self.settings = settings or load_settings()
        self.session = session or requests.Session()
        self.max_retries = max(0, max_retries)
        self.backoff_seconds = max(0.1, backoff_seconds)

    def _validate_credentials(self) -> None:
        if not self.settings.is_adzuna_configured:
            raise AdzunaAPIError(
                "Adzuna credentials are not configured. Set ADZUNA_APP_ID and ADZUNA_APP_KEY in .env."
            )

    def fetch_page(
        self,
        country_code: str,
        page: int,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """Fetch a single page from Adzuna with timeout and retry handling."""
        self._validate_credentials()

        country = country_code.strip().lower()
        if country not in SUPPORTED_COUNTRIES:
            raise AdzunaAPIError(
                f"Unsupported Adzuna country code '{country_code}'. "
                f"Supported codes: {', '.join(sorted(SUPPORTED_COUNTRIES))}."
            )

        url = f"{ADZUNA_BASE_URL}/{country}/search/{page}"
        query_params = {
            "app_id": self.settings.adzuna_app_id,
            "app_key": self.settings.adzuna_app_key,
            "content-type": "application/json",
            **{k: v for k, v in params.items() if v is not None and v != ""},
        }

        last_exception: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            try:
                logger.info(
                    "Requesting Adzuna API: country=%s page=%d what=%r where=%r attempt=%d",
                    country,
                    page,
                    params.get("what", ""),
                    params.get("where", ""),
                    attempt + 1,
                )
                response = self.session.get(
                    url,
                    params=query_params,
                    timeout=self.settings.api_timeout_seconds,
                )

                if response.status_code == 200:
                    try:
                        return response.json()
                    except ValueError as exc:
                        raise AdzunaAPIError("Adzuna API returned invalid JSON.") from exc

                if response.status_code in {400, 401, 403, 404}:
                    raise AdzunaAPIError(
                        f"Adzuna API client error (HTTP {response.status_code}): {response.text[:200]}"
                    )

                if response.status_code in _RETRYABLE_STATUS_CODES:
                    logger.warning(
                        "Adzuna API transient HTTP %d on attempt %d/%d",
                        response.status_code,
                        attempt + 1,
                        self.max_retries + 1,
                    )
                    last_exception = AdzunaAPIError(
                        f"Adzuna API temporary failure (HTTP {response.status_code})."
                    )
                else:
                    raise AdzunaAPIError(
                        f"Unexpected Adzuna API HTTP {response.status_code}: {response.text[:200]}"
                    )

            except (requests.Timeout, requests.ConnectionError) as exc:
                logger.warning(
                    "Adzuna API network/timeout error on attempt %d/%d: %s",
                    attempt + 1,
                    self.max_retries + 1,
                    exc,
                )
                last_exception = exc
            except requests.RequestException as exc:
                raise AdzunaAPIError(f"Adzuna request failed: {exc}") from exc

            if attempt < self.max_retries:
                sleep_time = self.backoff_seconds * (2**attempt)
                time.sleep(sleep_time)

        raise AdzunaAPIError(
            f"Adzuna API request failed after {self.max_retries + 1} attempts: {last_exception}"
        )

    def search_jobs(
        self,
        role: str,
        location: str = "",
        country_code: str = "us",
        page: int = 1,
        max_postings: int = 50,
        results_per_page: int = 25,
        what_exclude: Optional[str] = None,
        salary_min: Optional[int] = None,
        salary_max: Optional[int] = None,
        full_time: Optional[bool] = None,
        contract: Optional[bool] = None,
        permanent: Optional[bool] = None,
        sort_by: Optional[str] = None,
        apply_relevance_filter: bool = True,
    ) -> dict[str, Any]:
        """Search Adzuna across paginated results, normalize, deduplicate, and filter."""
        normalized_jobs: list[dict[str, Any]] = []
        total_api_count: Optional[int] = None
        pages_fetched = 0
        current_page = max(1, page)

        base_params: dict[str, Any] = {
            "what": role.strip(),
            "where": location.strip() if location else None,
            "results_per_page": min(50, max(1, results_per_page)),
            "what_exclude": what_exclude,
            "salary_min": salary_min,
            "salary_max": salary_max,
            "full_time": 1 if full_time else None,
            "contract": 1 if contract else None,
            "permanent": 1 if permanent else None,
            "sort_by": sort_by,
        }

        try:
            while len(normalized_jobs) < max_postings:
                payload = self.fetch_page(country_code, current_page, base_params)
                pages_fetched += 1

                if total_api_count is None and isinstance(payload.get("count"), int):
                    total_api_count = payload["count"]

                raw_results = payload.get("results")
                if not isinstance(raw_results, list) or not raw_results:
                    logger.info("No more Adzuna results at page %d.", current_page)
                    break

                for raw_item in raw_results:
                    if isinstance(raw_item, dict):
                        normalized_jobs.append(normalize_adzuna_job(raw_item, country_code))
                        if len(normalized_jobs) >= max_postings:
                            break

                if len(raw_results) < base_params["results_per_page"]:
                    break

                current_page += 1

        except AdzunaAPIError as exc:
            logger.error("Adzuna search aborted: %s", exc)
            return {
                "status": "error",
                "country_code": country_code.lower(),
                "total_api_count": total_api_count,
                "pages_fetched": pages_fetched,
                "raw_count": len(normalized_jobs),
                "deduped_count": 0,
                "filtered_count": 0,
                "jobs": [],
                "error": str(exc),
            }

        deduped = deduplicate_jobs(normalized_jobs)
        final_jobs = (
            filter_relevant_jobs(deduped, role=role, location=location)
            if apply_relevance_filter
            else deduped
        )

        status = "ok" if final_jobs else "empty"
        logger.info(
            "Adzuna search complete: status=%s raw=%d deduped=%d filtered=%d",
            status,
            len(normalized_jobs),
            len(deduped),
            len(final_jobs),
        )

        return {
            "status": status,
            "country_code": country_code.lower(),
            "total_api_count": total_api_count,
            "pages_fetched": pages_fetched,
            "raw_count": len(normalized_jobs),
            "deduped_count": len(deduped),
            "filtered_count": len(final_jobs),
            "jobs": final_jobs,
            "error": None,
        }


@tool("search_adzuna_jobs", args_schema=AdzunaSearchInput)
def search_adzuna_jobs(
    role: str,
    location: str = "",
    country_code: str = "us",
    page: int = 1,
    max_postings: int = 50,
    results_per_page: int = 25,
    what_exclude: Optional[str] = None,
    salary_min: Optional[int] = None,
    salary_max: Optional[int] = None,
    full_time: Optional[bool] = None,
    contract: Optional[bool] = None,
    permanent: Optional[bool] = None,
    sort_by: Optional[str] = None,
    apply_relevance_filter: bool = True,
) -> dict[str, Any]:
    """Search real job postings via the official Adzuna Jobs API.

    Fetches paginated listings, normalizes fields, removes duplicates, and filters
    out irrelevant postings based on the target role and location.
    """
    client = AdzunaClient()
    return client.search_jobs(
        role=role,
        location=location,
        country_code=country_code,
        page=page,
        max_postings=max_postings,
        results_per_page=results_per_page,
        what_exclude=what_exclude,
        salary_min=salary_min,
        salary_max=salary_max,
        full_time=full_time,
        contract=contract,
        permanent=permanent,
        sort_by=sort_by,
        apply_relevance_filter=apply_relevance_filter,
    )
