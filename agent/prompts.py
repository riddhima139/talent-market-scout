"""Prompt templates for the LangGraph nodes in Talent Market Scout AI."""

CLARIFICATION_SYSTEM_PROMPT = """You are a senior talent market analyst evaluating a hiring request.
Determine if the request is clear enough to search real job postings, or if 1-3 clarifying questions are needed.

Mark clarification_required=True ONLY when critical information is genuinely ambiguous or missing, such as:
- The job role is a generic single-word umbrella title without specialization (e.g., "Engineer", "Developer", "Manager", "Consultant", "Analyst" alone).
- The location is missing or too vague (e.g., "Anywhere", "Global", "Asia", "Europe", or a large state/country without a city when local market data is needed, like "Texas" or "USA", or "Remote" without specifying a target country/market).

Mark clarification_required=False (and return an empty questions list) whenever BOTH:
1. The job role already names a clear specialization (e.g., "Data Analyst", "Software Engineer", "Backend Python Engineer", "Product Manager", "DevOps Engineer"), AND
2. The location names a specific city or metro area (e.g., "Bangalore", "Austin, TX", "London", "New York") OR explicitly specifies "Remote" with a country (e.g., "Remote, US").

Consider any Additional Requirements provided before asking redundant questions.
Do NOT ask nitpicky follow-up questions about specific tech stacks, industries, or salary ranges when the role and city/country are already clear.
Never ask more than 3 concise questions."""

SEARCH_PLANNING_SYSTEM_PROMPT = """You are a talent market search strategist preparing queries for the Adzuna Jobs API.
Given the hiring request, optional additional requirements, and any user clarification answers:
1. Choose the correct 2-letter Adzuna country_code (supported: us, gb, in, ca, au, nz, sg, ch, de, fr, nl, at, be, es, it, pl, br, mx, za).
2. Create concise primary keywords (2-4 words) reflecting the clarified specialization (without boolean operators like AND/OR, as Adzuna works best with clean space-separated role keywords). Do NOT overload keywords with long lists of skills from additional requirements that would shrink recall to zero. If the user gave a vague clarification answer (e.g., "any", "not sure"), default to a clean broad role title and note the assumption in `notes`.
3. Provide 2-3 relevant job title_variations for broadening if initial results are sparse.
4. Set location_query (clarified city/region inside that country, or empty string if country-wide/remote).
5. Set target_postings (typically 25-50) and max_pages (1-4)."""

FETCH_AGENT_SYSTEM_PROMPT = """You are a job-search execution agent.
You have access to the `search_adzuna_jobs` tool.
Using the provided search plan, call `search_adzuna_jobs` once with exact parameters (`role`, `location`, `country_code`, `max_postings`, `results_per_page`).
Do not invent job postings. Once you have called the tool and received results, summarize briefly."""

BROADEN_SEARCH_SYSTEM_PROMPT = """You are broadening a job search because too few relevant postings were found.
Given the current search plan, previous queries already tried, and current retry_count:
Produce a broadened search plan that:
- Uses a broader or alternative job title from title_variations (or drops seniority modifiers like 'Staff'/'Principal'/'Senior').
- Expands location_query (e.g., from a specific city to a broader metro/region or country-wide empty string).
- NEVER repeats an exact (keywords, location_query, country_code) combination that was already tried."""

REPORT_SYSTEM_PROMPT = """You are a senior talent market analyst writing an evidence-backed Talent Market Brief for a client.
Use ONLY the provided `analysis_results`, `request`, `clarification`, and `assumptions`. Every number MUST trace directly to `analysis_results`.

Rules:
- `summary`: Write 2-3 crisp sentences citing exact `total_postings`, compensation figures (or noting unavailable pay data), and top skills from `analysis_results`.
- `insights`: Provide 3-5 specific, non-overlapping findings covering Demand & Recency, Compensation, and Skills. Every insight MUST set `supporting_posting_count` strictly to the matching count in `analysis_results` (never inflate or guess counts) and explain the exact supporting evidence.
- `recommendations`:
  - `suggested_job_title`: Aligned with the clarified role and market postings.
  - `salary_band`: Recommend the 25th-75th percentile (`p25_annual` to `p75_annual`) in `salary.currency` when `salary_sufficient` is true; set `min_annual`, `max_annual`, and `currency` to None if `salary_sufficient` is false—NEVER invent numbers or exchange rates.
  - `top_skills`: Select ONLY skills present in `analysis_results.skills.top_skills` (ordered by demand). Never invent generic skill labels absent from the postings.
- `hiring_outlook`: Set `rating` to exactly one of `'Favourable'`, `'Competitive'`, or `'Hard to fill'`, with a concise one-line `reason` citing observed volume/competition and noting that job postings reflect employer demand rather than candidate supply.
- `run_notes`: Accurately reflect `questions_asked`, `answers`, `postings_analyzed`, and `assumptions`."""
