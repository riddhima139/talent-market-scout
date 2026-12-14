"""Deterministic demand and salary analysis services for Talent Market Scout AI."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from statistics import median
from typing import Any, Optional

# Standard annualization multipliers when salary_period is explicitly known.
PERIOD_MULTIPLIERS: dict[str, tuple[float, str]] = {
    "annual": (1.0, "annual"),
    "yearly": (1.0, "annual"),
    "year": (1.0, "annual"),
    "monthly": (12.0, "12 months/year"),
    "month": (12.0, "12 months/year"),
    "weekly": (52.0, "52 weeks/year"),
    "week": (52.0, "52 weeks/year"),
    "daily": (260.0, "260 workdays/year"),
    "day": (260.0, "260 workdays/year"),
    "hourly": (2080.0, "2,080 work hours/year"),
    "hour": (2080.0, "2,080 work hours/year"),
}

MIN_SUFFICIENT_SALARIES = 3


def _percentile(sorted_values: list[float], pct: float) -> Optional[float]:
    """Compute linear-interpolated percentile on a sorted non-empty list."""
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return round(sorted_values[0], 2)
    k = (len(sorted_values) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_values) - 1)
    if f == c:
        return round(sorted_values[f], 2)
    d0 = sorted_values[f] * (c - k)
    d1 = sorted_values[c] * (k - f)
    return round(d0 + d1, 2)


def _deduplicate_by_id(postings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ensure unique postings by job_id to prevent double counting across batches."""
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for idx, job in enumerate(postings):
        jid = str(job.get("job_id") or f"idx-{idx}")
        if jid in seen:
            continue
        seen.add(jid)
        unique.append(job)
    return unique


def analyze_demand(postings: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze total unique postings, posting recency, top employers, and demand observations."""
    unique_postings = _deduplicate_by_id(postings)
    total = len(unique_postings)
    if total == 0:
        return {
            "total_postings": 0,
            "recency": {
                "last_7_days": 0,
                "last_30_days": 0,
                "older_than_30_days": 0,
                "unknown_date": 0,
            },
            "top_employers": [],
            "demand_observations": ["No relevant postings were available for demand analysis."],
        }

    now = datetime.now(timezone.utc)
    last_7 = 0
    last_30 = 0
    older = 0
    unknown_date = 0
    employers: Counter[str] = Counter()

    for job in unique_postings:
        company = (job.get("company") or "").strip()
        if company:
            employers[company] += 1

        posted_raw = job.get("posted_at")
        if not posted_raw:
            unknown_date += 1
            continue
        try:
            posted_dt = datetime.fromisoformat(str(posted_raw).replace("Z", "+00:00"))
            if posted_dt.tzinfo is None:
                posted_dt = posted_dt.replace(tzinfo=timezone.utc)
            age_days = max(0, (now - posted_dt).days)
            if age_days <= 7:
                last_7 += 1
            elif age_days <= 30:
                last_30 += 1
            else:
                older += 1
        except ValueError:
            unknown_date += 1

    top_employers = [
        {"employer": name, "posting_count": count}
        for name, count in employers.most_common(10)
    ]

    observations: list[str] = [
        f"Analyzed {total} unique relevant job postings across {len(employers)} identified employers."
    ]
    recent_total = last_7 + last_30
    known_dates = total - unknown_date
    if known_dates > 0:
        recent_pct = round((recent_total / known_dates) * 100.0, 1)
        observations.append(
            f"{recent_total} of {known_dates} dated postings ({recent_pct}%) were posted within the last 30 days."
        )
    if top_employers:
        leader = top_employers[0]
        observations.append(
            f"Top hiring employer in sample: {leader['employer']} ({leader['posting_count']} posting(s))."
        )

    return {
        "total_postings": total,
        "recency": {
            "last_7_days": last_7,
            "last_30_days": last_30,
            "older_than_30_days": older,
            "unknown_date": unknown_date,
        },
        "top_employers": top_employers,
        "demand_observations": observations,
    }


def _extract_salary_batch_observations(
    batch: list[dict[str, Any]],
    active_currency: str,
) -> tuple[list[float], list[float], list[float], int, Counter[str], int]:
    """Extract annualized salary observations from a batch for a single currency."""
    lows: list[float] = []
    highs: list[float] = []
    midpoints: list[float] = []
    predicted_count = 0
    converted_periods: Counter[str] = Counter()
    excluded_unsupported_period = 0

    for job in batch:
        if job.get("currency") != active_currency:
            continue

        s_min = job.get("salary_min")
        s_max = job.get("salary_max")
        if s_min is None and s_max is None:
            continue

        # Exclude non-positive values; never treat missing/0 as valid salary.
        if (s_min is not None and float(s_min) <= 0) and (s_max is not None and float(s_max) <= 0):
            continue

        raw_period = str(job.get("salary_period") or "annual").strip().lower()
        if raw_period not in PERIOD_MULTIPLIERS:
            excluded_unsupported_period += 1
            continue

        multiplier, _ = PERIOD_MULTIPLIERS[raw_period]
        if multiplier != 1.0:
            converted_periods[raw_period] += 1

        if job.get("salary_is_predicted") is True:
            predicted_count += 1

        lo = float(s_min) * multiplier if (s_min is not None and float(s_min) > 0) else None
        hi = float(s_max) * multiplier if (s_max is not None and float(s_max) > 0) else None

        if lo is not None and hi is not None:
            if lo > hi:
                lo, hi = hi, lo
            lows.append(lo)
            highs.append(hi)
            midpoints.append((lo + hi) / 2.0)
        elif lo is not None:
            lows.append(lo)
            highs.append(lo)
            midpoints.append(lo)
        elif hi is not None:
            lows.append(hi)
            highs.append(hi)
            midpoints.append(hi)

    return lows, highs, midpoints, predicted_count, converted_periods, excluded_unsupported_period


def analyze_salaries(
    postings: list[dict[str, Any]],
    preferred_currency: str = "USD",
    batch_size: int = 50,
) -> dict[str, Any]:
    """Analyze annual salary distribution with period normalization and batch reconciliation."""
    unique_postings = _deduplicate_by_id(postings)
    total = len(unique_postings)
    assumptions: list[str] = []

    if total == 0:
        return {
            "currency": None,
            "postings_with_salary": 0,
            "disclosed_percentage": None,
            "predicted_salary_count": 0,
            "salary_sufficient": False,
            "batches_processed": 0,
            "min_annual": None,
            "max_annual": None,
            "median_annual": None,
            "p25_annual": None,
            "p75_annual": None,
            "assumptions": ["No job postings were available for salary analysis."],
        }

    currencies_seen: Counter[str] = Counter()
    for job in unique_postings:
        s_min = job.get("salary_min")
        s_max = job.get("salary_max")
        curr = job.get("currency")
        if curr and (
            (s_min is not None and float(s_min) > 0)
            or (s_max is not None and float(s_max) > 0)
        ):
            currencies_seen[curr] += 1

    if not currencies_seen:
        return {
            "currency": None,
            "postings_with_salary": 0,
            "disclosed_percentage": 0.0,
            "predicted_salary_count": 0,
            "salary_sufficient": False,
            "batches_processed": 1,
            "min_annual": None,
            "max_annual": None,
            "median_annual": None,
            "p25_annual": None,
            "p75_annual": None,
            "assumptions": [
                "No postings disclosed positive salary values; missing salaries were excluded and never treated as zero."
            ],
        }

    target_currency = preferred_currency.upper()
    if currencies_seen.get(target_currency, 0) > 0:
        active_currency = target_currency
        excluded_fx = sum(currencies_seen.values()) - currencies_seen[target_currency]
        if excluded_fx > 0:
            assumptions.append(
                f"Excluded {excluded_fx} salary posting(s) in other currencies to avoid inventing exchange rates."
            )
    else:
        active_currency = currencies_seen.most_common(1)[0][0]
        assumptions.append(
            f"Preferred currency {target_currency} was not present; reported native {active_currency} figures without inventing exchange rates."
        )

    # Process in batches and reconcile using underlying observations (never averaging batch medians).
    effective_batch_size = max(1, batch_size)
    all_lows: list[float] = []
    all_highs: list[float] = []
    all_midpoints: list[float] = []
    total_predicted = 0
    total_converted: Counter[str] = Counter()
    total_excluded_period = 0
    batches_processed = 0

    for start in range(0, total, effective_batch_size):
        batch = unique_postings[start : start + effective_batch_size]
        batches_processed += 1
        lo, hi, mid, pred, conv, excl_p = _extract_salary_batch_observations(batch, active_currency)
        all_lows.extend(lo)
        all_highs.extend(hi)
        all_midpoints.extend(mid)
        total_predicted += pred
        total_converted.update(conv)
        total_excluded_period += excl_p

    for period_name, cnt in total_converted.items():
        _, rule_desc = PERIOD_MULTIPLIERS[period_name]
        assumptions.append(f"Converted {cnt} {period_name} salary posting(s) to annual ({rule_desc}).")

    if total_excluded_period > 0:
        assumptions.append(
            f"Excluded {total_excluded_period} salary posting(s) with unsupported salary periods."
        )

    count_with_salary = len(all_midpoints)
    disclosed_pct = round((count_with_salary / total) * 100.0, 1)

    if total_predicted > 0:
        assumptions.append(
            f"{total_predicted} of {count_with_salary} salary entries were flagged by Adzuna as predicted estimates."
        )

    if count_with_salary == 0:
        return {
            "currency": active_currency,
            "postings_with_salary": 0,
            "disclosed_percentage": 0.0,
            "predicted_salary_count": 0,
            "salary_sufficient": False,
            "batches_processed": batches_processed,
            "min_annual": None,
            "max_annual": None,
            "median_annual": None,
            "p25_annual": None,
            "p75_annual": None,
            "assumptions": assumptions + ["No valid annualizable salaries remained after filtering."],
        }

    salary_sufficient = count_with_salary >= MIN_SUFFICIENT_SALARIES
    if not salary_sufficient:
        assumptions.append(
            f"Only {count_with_salary} salary observation(s) available (< {MIN_SUFFICIENT_SALARIES}); "
            "compensation statistics have low statistical reliability."
        )

    sorted_mids = sorted(all_midpoints)
    return {
        "currency": active_currency,
        "postings_with_salary": count_with_salary,
        "disclosed_percentage": disclosed_pct,
        "predicted_salary_count": total_predicted,
        "salary_sufficient": salary_sufficient,
        "batches_processed": batches_processed,
        "min_annual": round(min(all_lows), 2),
        "max_annual": round(max(all_highs), 2),
        "median_annual": round(float(median(sorted_mids)), 2),
        "p25_annual": _percentile(sorted_mids, 25.0),
        "p75_annual": _percentile(sorted_mids, 75.0),
        "assumptions": assumptions,
    }
