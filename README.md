# Talent Market Scout AI

An evidence-backed, human-in-the-loop (HITL) AI agent built with **LangGraph**, **LangChain**, **Google Gemini / OpenAI**, **Adzuna Jobs API**, **Pydantic**, **Plotly**, and **Streamlit** to analyze live talent markets and generate structured **Talent Market Briefs** (JSON & Markdown).

- **Live Deployed App:** https://talent-market-scout-gdwzpghhaoraksqzmhxgjl.streamlit.app/
- **Public Repository:** https://github.com/riddhima139/talent-market-scout

---

## Key Features

- **LangGraph `StateGraph` Orchestration:** Stateful workflow with `TypedDict` (`AgentState`), two explicit conditional routing decisions (`route_after_clarity` for clarify vs. skip, `route_after_check_postings` for analyze vs. broaden), `MemorySaver` checkpointer, and `InMemoryStore` long-term preference memory.
- **True Human-in-the-Loop (`interrupt()` + `Command(resume=...)`):** Pauses mid-execution when a hiring request is ambiguous (e.g., `"Engineer"` in `"Texas"`), preserves state across Streamlit reruns via a consistent `thread_id`, and supports an optional second pause (`plan_approval_node`) to review or edit the Adzuna search plan before fetching.
- **Tool-Bound Job Search (`@tool`):** Wraps the official Adzuna Jobs API (`tools/jobs_api.py`) as a LangChain `@tool` bound to the LLM (`llm.bind_tools([search_adzuna_jobs])`) with pagination, timeouts, exponential backoff retries, deduplication, salary-period detection, and relevance filtering.
- **Bounded Search Broadening:** Automatically broadens keywords/location when `< 15` unique postings are found, capped at **2 retries** without repeating previous queries.
- **Parallel Batch Skill Analysis (`Send` API):** Fans out postings across parallel 50-posting `extract_skill_batch_node` workers using LangGraph `Send` and merges unique `posting_id` sets without double counting (>200 postings supported).
- **Grounded Market Analytics & Retries:**
  - **Demand:** Total unique postings, 7d/30d recency distribution, top hiring employers.
  - **Compensation:** Min, max, median, 25th & 75th percentiles, disclosure %, and period annualization—never inventing missing salaries or FX rates.
  - **Skills:** Taxonomy regex + LLM-assisted extraction, alias normalization (`Postgres` → `PostgreSQL`, `k8s` → `Kubernetes`), per-posting deduplication, posting ID traceability, and strict grounding of report recommendations.
  - **Structured Output Resilience:** Primary-provider repair retry, automatic alternate-provider fallback (Gemini ↔ OpenAI when configured), and deterministic Python fallback report (`build_fallback_report`).
- **Interactive 8-Page Streamlit Dashboard:** Dark midnight-indigo SaaS UI (`app.py`, `ui/`) with one-click demo presets, live sidebar API/thread status card, equal-height KPI cards, interactive Plotly charts, posting-ID skill traceability, confidence badges (`High`/`Medium`/`Low`), hiring outlook (`Favourable`/`Competitive`/`Hard to fill`), and JSON/Markdown downloads.

---

## Architecture Overview

```mermaid
flowchart TD
    START([START]) --> intake[intake_node<br/>Validate & load LangGraph Store prefs]
    intake -->|invalid inputs| END([END])
    intake -->|valid| assess[assess_clarity_node]
    assess -->|ambiguous| clarify[clarification_node<br/>HITL interrupt / Command resume]
    assess -->|clear| plan[search_planning_node]
    clarify --> plan
    plan -->|require_plan_approval| approve[plan_approval_node<br/>Optional 2nd HITL pause]
    plan -->|auto| fetch[fetch_jobs_node<br/>@tool search_adzuna_jobs + dedupe]
    approve --> fetch
    fetch --> check[check_postings_node]
    check -->|< 15 postings & retries < 2| broaden[broaden_search_node]
    broaden --> fetch
    check -->|enough or max retries| prep[prepare_analysis_node]
    prep -->|LangGraph Send batches| batch[extract_skill_batch_node<br/>Parallel LLM + regex]
    batch --> analyze[analysis_node<br/>Demand, salary & merged skills]
    analyze --> report[report_node<br/>Pydantic MarketReport + grounding]
    report --> END
```

---

## Project Structure

```text
talent-market-scout/
├── app.py                              # Main Streamlit entrypoint & 8-page SaaS navigation
├── ui/
│   ├── styles.py                       # Dark midnight-indigo SaaS design system CSS
│   ├── components.py                   # Reusable KPI cards, context strip, badges & states
│   ├── charts.py                       # Interactive Plotly visualizations
│   ├── helpers.py                      # Pure UI formatting, filtering & aggregation helpers
│   └── pages/                          # 8 modular pages (Overview, New Analysis, Salary, Skills, Demand, Explorer, Insights, Reports)
├── config.py                           # Environment loading (Gemini/OpenAI/Adzuna) & logging
├── demo_runs.py                        # Live CLI demo for Test A (Clear) & Test B (Ambiguous HITL)
├── requirements.txt                    # Project dependencies
├── .env.example                        # Public environment variable template
├── .gitignore                          # Excludes .env, .venv, __pycache__, etc.
├── agent/
│   ├── graph.py                        # StateGraph, 4 conditional edges, Send fan-out, MemorySaver & Store
│   ├── nodes.py                        # 11 workflow nodes (intake -> parallel batches -> report)
│   ├── prompts.py                      # System prompts for LLM nodes
│   ├── schemas.py                      # Pydantic v2 models (MarketReport, SearchPlan, etc.)
│   └── state.py                        # TypedDict AgentState
├── tools/
│   └── jobs_api.py                     # Adzuna API client & @tool search_adzuna_jobs
├── services/
│   ├── salary_analysis.py              # Demand, recency & salary statistics + batching
│   ├── skills_analysis.py              # Skill taxonomy, alias merging & batching
│   └── report_generator.py             # Confidence thresholds, outlook & JSON/MD rendering
├── samples/                            # Saved live sample runs (JSON & Markdown)
├── docs/
│   ├── architecture_and_failures.md    # 1-page architecture, HITL, failure-mode & roadmap write-up
│   └── demo_walkthrough.md             # 2–3 minute demo walkthrough script
└── tests/                              # Automated pytest test suite (mocked APIs)
```

---

## Quick Start (Windows PowerShell)

```powershell
# 1. Navigate to the project directory
cd talent-market-scout

# 2. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
Copy-Item .env.example .env
# Edit .env and add GEMINI_API_KEY (or OPENAI_API_KEY), ADZUNA_APP_ID, and ADZUNA_APP_KEY

# 5. Run automated tests (mocked APIs)
pytest -v

# 6. Run live CLI demonstration (Test A Clear + Test B Ambiguous HITL)
python demo_runs.py

# 7. Launch the Streamlit application
streamlit run app.py
```

---

## Confidence Thresholds & Hiring Outlook

Confidence levels are enforced deterministically in Python (`services/report_generator.py`) rather than trusting raw LLM self-assessment:

| Confidence Tag | Threshold | Meaning |
| :--- | :--- | :--- |
| **High** | `>= 20` total postings AND `>= 15` supporting postings | Strong, consistent evidence across many postings; safe to share |
| **Medium** | `>= 10` total postings AND `>= 6` supporting postings | Partial or mixed evidence; share with a caveat |
| **Low** | `< 10` total postings OR `< 6` supporting postings | Thin evidence; directional only |

**Hiring Outlook** (`Favourable` / `Competitive` / `Hard to fill`) always notes that job postings measure employer demand rather than candidate supply.

---

## Sample Runs Included

- **Clear Request (`Data Analyst` | `Bangalore` | `2-4 years`):** [test_a_clear_report.json](samples/test_a_clear_report.json) | [test_a_clear_report.md](samples/test_a_clear_report.md)
- **Ambiguous Request (`Engineer` | `Texas` → clarified to `Software Engineer` | `Austin, TX`):** [test_b_ambiguous_report.json](samples/test_b_ambiguous_report.json) | [test_b_ambiguous_report.md](samples/test_b_ambiguous_report.md)

---

## Known Limitations

- **Truncated job descriptions from Adzuna:** The Adzuna Search API returns truncated description snippets (~500 characters) rather than full job descriptions, which can undercount skills mentioned lower in the posting.
- **Estimated & partial salary disclosures:** Many postings omit pay or include Adzuna's `salary_is_predicted` estimates; postings without explicit period cues rely on conservative numeric sanity heuristics, and cross-currency postings are never converted via invented FX rates.
- **Employer demand vs. candidate supply:** Job postings measure active employer demand and competition, not available candidate supply or applicant-to-hire ratios.
- **In-memory persistence:** `MemorySaver` and `InMemoryStore` keep thread checkpoints and user preferences in process memory; restarting the Streamlit server clears active threads and stored preferences (replaceable with SQLite/Postgres savers in production).
