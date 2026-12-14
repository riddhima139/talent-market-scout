# Architecture, HITL, Failure Modes & Roadmap — Talent Market Scout AI

## 1. System Architecture

Talent Market Scout AI is structured into four decoupled layers:

1. **Presentation (`app.py`, `ui/`):** An 8-page Streamlit B2B SaaS dashboard (`Overview`, `New Market Analysis`, `Salary Intelligence`, `Skill Intelligence`, `Hiring Demand`, `Job Explorer`, `AI Insights & Recommendations`, `Reports & History`). The compiled LangGraph workflow and `InMemoryStore` are cached via `@st.cache_resource` so checkpoints and preferences survive Streamlit reruns, keyed by `thread_id` in `st.session_state`.
2. **Orchestration (`agent/`):** A LangGraph `StateGraph` sharing a `TypedDict` (`AgentState`) with explicit conditional edges and parallel `Send` fan-out:
   - `intake_node` → validates required inputs (`role`, `location`) and loads/persists user preferences (`currency`, `work_mode`) in LangGraph `InMemoryStore`.
   - `assess_clarity_node` + `route_after_clarity` → explicit graph conditional edge choosing either `"ask_user"` (`clarification_node`) or `"skip"` (`search_planning_node`).
   - `search_planning_node` → generates Adzuna `country_code`, `keywords`, `title_variations`, and `location_query`, resolving clarified role/location.
   - `route_after_planning` → optional second HITL pause (`plan_approval_node`) when `require_plan_approval=True`, allowing the user to approve or edit search parameters before fetching.
   - `fetch_jobs_node` → binds `search_adzuna_jobs` (`@tool`) to the LLM (`bind_tools`) and deduplicates postings.
   - `check_postings_node` + `route_after_check_postings` → loops to `broaden_search_node` up to **2 retries** when `< 15` unique postings are collected, tracking `tried_queries` to avoid duplicate queries.
   - `prepare_analysis_node` + `fan_out_skill_batches` → uses LangGraph `Send` to run `extract_skill_batch_node` in parallel across 50-posting batches, merging into `analysis_node` and `report_node`.
3. **External Tools (`tools/jobs_api.py`):** `AdzunaClient` queries `api.adzuna.com/v1/api/jobs/{country}/search/{page}` with timeouts, exponential backoff retries, schema normalization (including magnitude-guarded hourly/daily/monthly `salary_period` inference), and role/location relevance filtering.
4. **Analytics & Reporting (`services/`):** Python computes exact demand, recency, median/P25/P75 salary stats, and merged skill counts with unique `posting_ids` (`>200` postings handled without double counting). `ground_report_to_analysis()` enforces deterministic `High`/`Medium`/`Low` confidence thresholds and grounds `top_skills` strictly to observed data.

---

## 2. Human-in-the-Loop (HITL)

When `assess_clarity_node` flags ambiguity (e.g., `"Engineer"` in `"Texas"`), `route_after_clarity` routes to `clarification_node`, which invokes `langgraph.types.interrupt({"questions": ..., "reasoning": ...})`. `MemorySaver` snapshots the exact `AgentState` under `thread_id`, and Streamlit renders an inline clarification form. Submitting answers calls `graph.stream(Command(resume=answers), config={"configurable": {"thread_id": thread_id}})`, resuming from `clarification_node` with `_normalize_answers()` preserving exact question keys and flagging vague/non-specific responses. Optionally, `require_plan_approval=True` triggers a second `interrupt()` at `plan_approval_node` so users can edit keywords, country, or target volume before fetching.

---

## 3. Failure Modes & Mitigations

| Failure Mode | Impact if Unhandled | Mitigation Implemented |
| :--- | :--- | :--- |
| **Ambiguous user request** (e.g., `"Engineer"` in `"Texas"`) | Irrelevant job results & skewed stats | `assess_clarity_node` + `route_after_clarity` routes to `clarification_node` (`interrupt()`), resuming via `Command(resume=...)` on `MemorySaver`. |
| **Vague clarification answers** (e.g., `"any"`, `"not sure"`) | Broken search query or silent assumptions | `_is_vague_answer()` detects non-specific answers, records an explicit assumption in `run_notes`, and defaults to a clean broad title. |
| **LLM rephrasing questions on node replay** | Dict lookup misses user answers | `_normalize_answers()` preserves exact user-answered question keys on resume. |
| **Adzuna rate limits (`429`), `5xx`, or timeouts** | Pipeline crash | `AdzunaClient` uses `timeout=15s` and exponential backoff retries; `400`/`401`/`403` fail fast. |
| **Upstream API/LLM failure with 0 postings** | Fabricated or empty "success" report | `route_after_check_postings` skips retries; `report_node` aborts report synthesis and surfaces exact errors. |
| **Missing, hourly, or multi-currency salaries** | `0` pulling down median, unscaled hourly pay, or guessed FX | Non-positive salaries are excluded; `_infer_salary_period()` tags hourly/daily/monthly pay for annualization; non-matching currencies are excluded or reported natively without invented FX. |
| **>200 postings / repeated skills in one ad** | Context overflow or inflated counts | LangGraph `Send` fans out 50-posting batches; `merge_skill_batches()` uses `skill -> set[posting_id]`; salary stats merge raw observations. |
| **Malformed LLM output or overconfident/invented claims** | Schema errors or `"High"` confidence on thin data | `_invoke_structured_with_retry()` repairs/falls back across Gemini/OpenAI; `ground_report_to_analysis()` enforces sample-size confidence thresholds and observed-only skills; `build_fallback_report()` guarantees valid output. |
| **Truncated Adzuna snippets & unlabeled hourly rates** *(residual limitation)* | Skills lower in full JDs can be missed; rare unlabeled pay rates stay unscaled | Documented transparently in `run_notes` and `README.md`; conservative numeric checks prevent false 2080× scaling on ambiguous text. |

---

## 4. What's Next

- **Full Job Description Enrichment:** Fetch full posting pages or integrate a second jobs source (e.g., Greenhouse/Lever/USAJobs) to overcome Adzuna's ~500-character description snippet truncation.
- **Persistent Checkpointing & Storage:** Swap `MemorySaver` and `InMemoryStore` for `PostgresSaver` / `SqliteSaver` so paused threads and user preferences survive server restarts.
- **Live FX & Multi-Currency Benchmarking:** Integrate an auditable exchange-rate feed (dated and cited in `run_notes`) for cross-border role comparisons.
- **Supply-Side Signal Integration:** Pair job-ad demand volume with candidate supply benchmarks so `HiringOutlook` reflects true market tightness rather than demand alone.
