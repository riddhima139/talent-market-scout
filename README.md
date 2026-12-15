<div align="center">

# Talent Market Scout AI

### From hiring intent to evidence-backed market intelligence

A human-in-the-loop AI research agent for demand, compensation, skills and hiring recommendations — powered by real job postings.

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Stateful_Agents-16803C?style=flat-square)
![LangChain](https://img.shields.io/badge/LangChain-Tool_Calling-176B87?style=flat-square)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-E92063?style=flat-square)
![Adzuna](https://img.shields.io/badge/Data-Adzuna-334155?style=flat-square)

[![Launch live app](https://img.shields.io/badge/Launch-Live_Application-16803C?style=for-the-badge&logo=streamlit&logoColor=white)](https://talent-market-scout-gdwzpghhaoraksqzmhxgjl.streamlit.app/)
[![Watch demo](https://img.shields.io/badge/Watch-Video_Demo-2563EB?style=for-the-badge&logo=googledrive&logoColor=white)](https://drive.google.com/file/d/1eaGSZtB-_1ulMgaOmcpmDo5IDu1wrijX/view?usp=sharing)

[Quick start](#quick-start) · [Architecture](#architecture) · [Sample runs](#sample-runs) · [Technical write-up](docs/architecture_and_failures.md)

</div>

---

## Start here

| Explore | What to look for |
|---|---|
| [Live application](https://talent-market-scout-gdwzpghhaoraksqzmhxgjl.streamlit.app/) | Submit a hiring request and inspect the resulting brief |
| [Video walkthrough](https://drive.google.com/file/d/1eaGSZtB-_1ulMgaOmcpmDo5IDu1wrijX/view?usp=sharing) | See the complete project demonstration |
| [Clear request](samples/test_a_clear_report.md) · [Ambiguous request](samples/test_b_ambiguous_report.md) | Compare direct execution with human clarification |
| [Technical write-up](docs/architecture_and_failures.md) | Understand architectural choices and failure modes |
| [Run locally](#quick-start) | Reproduce the workflow with your own credentials |

## Explore the project

| Start here | Explore the engineering |
|---|---|
| [Overview](#overview) | [Graph architecture](#architecture) |
| [Key features](#key-features) | [Evidence and methodology](#evidence-and-analytical-methodology) |
| [Project demonstration](#project-demonstration) | [Structured output](#prompting-and-structured-output) |
| [Sample runs](#sample-runs) | [Failure handling](#robustness-and-failure-handling) |
| [Quick start](#quick-start) | [Testing](#testing-and-reviewer-walkthrough) |
| [Repository structure](#repository-structure) | [Known limitations](#known-limitations-and-next-steps) |

## Overview

Talent Market Scout AI is a human-in-the-loop research agent that helps recruiters and customer success managers understand hiring markets before launching a recruitment campaign. Given a role, location and optional hiring preferences, it collects real job advertisements through Adzuna and produces a structured brief covering demand, compensation, skills and hiring outlook.

Rather than relying on an LLM to invent market statistics, the workflow separates data collection, numerical analysis and report synthesis. Ambiguous requests can be clarified before API calls are made, and thin evidence is explicitly acknowledged.

| Capability | What the user receives |
|---|---|
| Demand | Deduplicated posting volume, recent activity and leading employers |
| Compensation | Annual salary median, middle 50%, disclosure coverage and caveats |
| Skills | Ranked, normalized skills with posting-level evidence |
| Recommendations | Suggested job title, compensation band and skills to prioritize |
| Hiring outlook | Directional assessment with an explanation |
| Reporting | Downloadable JSON and Markdown, including run notes |

## Key features

| Agent intelligence | Engineering reliability |
|---|---|
| Adaptive clarification before retrieval | Typed state and explicit conditional edges |
| Optional human approval of search plans | Checkpointed interruption and resumption |
| Real job search through model-bound tools | Deduplication and bounded search broadening |
| Interactive Streamlit dashboard | Parallel skill extraction using `Send` |
| Evidence-aware JSON and Markdown reports | Structured-output repair and provider fallback |
| User preference memory | Deterministic reporting fallback |

## Project demonstration

Watch the [complete project video demonstration](https://drive.google.com/file/d/1eaGSZtB-_1ulMgaOmcpmDo5IDu1wrijX/view?usp=sharing), or follow the [reviewer walkthrough](#testing-and-reviewer-walkthrough) to exercise the agent yourself.

> [!TIP]
> Start with the video or the live application. To inspect the output without API credentials, open the [saved sample reports](#sample-runs).

## Quick start

### Prerequisites

- Python 3.10 or newer (use Python 3.11 as a suggested local environment), Git and internet access.
- An [Adzuna developer account](https://developer.adzuna.com/) with an application ID and key.
- At least one LLM API key: [Google Gemini](https://aistudio.google.com/apikey) or [OpenAI](https://platform.openai.com/api-keys).

### 1. Clone and install

```bash
git clone https://github.com/riddhima139/talent-market-scout.git
cd talent-market-scout
python -m venv .venv
```

Activate the environment:

**Windows PowerShell**

```powershell
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
```

**macOS / Linux**

```bash
source .venv/bin/activate
cp .env.example .env
```

```bash
python -m pip install -r requirements.txt
```

### 2. Configure credentials

Edit `.env` using the supplied [.env.example](.env.example) template. Select a provider for which you have a valid key and model access.

| Variable | Purpose |
|---|---|
| `LLM_PROVIDER` | `gemini` or `openai` |
| `GEMINI_API_KEY` | Gemini credentials when using Gemini |
| `GEMINI_MODEL` | Gemini model identifier; use an available model |
| `OPENAI_API_KEY` | OpenAI credentials when using OpenAI or enabling fallback |
| `OPENAI_MODEL` | OpenAI model identifier |
| `ADZUNA_APP_ID` | Adzuna application identifier |
| `ADZUNA_APP_KEY` | Adzuna application secret |
| `LOG_LEVEL` | Logging verbosity; template uses `INFO` |

Keep unused provider credentials empty rather than leaving placeholder keys.

> [!IMPORTANT]
> Never commit `.env` or real credentials. External API quotas and charges may apply.

### 3. Launch the dashboard

```bash
streamlit run app.py
```

Open the local URL printed by Streamlit (normally `http://localhost:8501`). Enter a hiring request, answer clarification questions if prompted, optionally review the search plan, and inspect or export the resulting brief.

### 4. Run the CLI demonstration and tests

```bash
python demo_runs.py
python -m pytest -v
```

The CLI demonstrates clear and ambiguous hiring requests using live services. The automated test suite uses mocked API interactions. Saved reports can also be inspected without API credentials in [`samples/`](samples/).

## Architecture

The workflow is implemented as a compiled `StateGraph(AgentState)`. Routing, pause/resume and batch dispatch are graph operations rather than UI-only control flow.

```mermaid
flowchart TD
    S([START]) --> I[Intake]
    I -->|Invalid| E([END])
    I -->|Valid| C[Assess clarity]
    C -->|Ambiguous| H[Clarification interrupt]
    C -->|Clear| P[Search planning]
    H -->|Resume with answers| P
    P -->|Approval enabled| A[Plan approval interrupt]
    P -->|Automatic| F[Fetch jobs]
    A -->|Resume| F
    F --> K[Check postings]
    K -->|Insufficient and retries remain| B[Broaden search]
    B --> F
    K -->|Sufficient, exhausted or upstream failure| T[Prepare analysis]
    T -->|Send: batches of 50| W[Parallel skill extraction]
    T -->|No postings| M[Market analysis]
    W --> M
    M --> R[Structured report]
    R --> E
    classDef human fill:#fef3c7,stroke:#b45309,color:#78350f
    classDef decision fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef analysis fill:#dcfce7,stroke:#15803d,color:#14532d
    class H,A human
    class C,K decision
    class T,W,M,R analysis
```

*Amber: human review · Blue: routing decisions · Green: analysis and reporting.*

### Design decisions and trade-offs

| Decision | Rationale | Trade-off |
|---|---|---|
| Explicit state graph instead of an unrestricted agent loop | Makes routing, retry limits and human review inspectable | Additional orchestration code |
| Clarify before retrieval | Reduces irrelevant searches and wasted API calls | Ambiguous requests require user interaction |
| Separate numerical aggregation from LLM synthesis | Keeps market statistics tied to collected data | Extraction and interpretation can still be imperfect |
| Parallel batches of 50 | Bounds individual skill-extraction workloads | Additional model calls and merge logic |
| Pydantic contracts and deterministic fallback | Preserves a usable report when model formatting fails | Fallback prose may be less nuanced |
| In-memory checkpoints and preference store | Simplifies local execution and demonstration | State is lost when the process restarts |

### Graph nodes

<details>
<summary><b>Expand all 12 graph nodes and their responsibilities</b></summary>


| Node in `agent/nodes.py` | Responsibility |
|---|---|
| `intake_node` | Validate inputs and load saved preferences |
| `assess_clarity_node` | Decide whether role or location needs clarification |
| `clarification_node` | Pause for targeted answers and resolve the request |
| `search_planning_node` | Prepare search parameters |
| `plan_approval_node` | Optionally let the user review or edit the plan |
| `fetch_jobs_node` | Execute job-search tool calls and collect postings |
| `check_postings_node` | Assess whether sufficient postings are available |
| `broaden_search_node` | Revise search parameters within the retry budget |
| `prepare_analysis_node` | Initialize batch analysis |
| `extract_skill_batch_node` | Extract skill evidence from a subset of postings |
| `analysis_node` | Aggregate market statistics and skill evidence |
| `report_node` | Produce and ground the structured market brief |

</details>

### Typed state

[`agent/state.py`](agent/state.py) defines the shared `AgentState` using `TypedDict`.

<details>
<summary><b>Expand the state schema and reducers</b></summary>


| Field | Responsibility |
|---|---|
| `user_id` | Identity used for preferences |
| `role`, `location` | Original hiring scope |
| `experience`, `work_mode`, `currency` | Hiring preferences |
| `additional_requirements` | Additional request context |
| `require_plan_approval` | Enables the second human review |
| `clarification_required` | Whether the request needs clarification |
| `clarification_reasoning` | Reason for requesting clarification |
| `clarification_questions`, `clarification_answers` | Questions and responses |
| `resolved_role`, `resolved_location` | Refined search scope |
| `search_plan` | Search parameters and planning context |
| `messages` | Model/tool conversation; uses `add_messages` reducer |
| `job_postings` | Collected posting records |
| `retry_count`, `enough_jobs` | Bounded search control |
| `skill_batch_outputs` | Parallel results accumulated by a custom reducer |
| `analysis_results` | Aggregated market evidence |
| `final_report`, `markdown_report` | Structured and readable deliverables |
| `error_messages`, `run_notes` | Diagnostics, assumptions and execution history |

</details>

### Routing and human-in-the-loop

[`agent/graph.py`](agent/graph.py) defines explicit routing functions for input validation, clarity, plan approval and posting sufficiency. A separate conditional dispatch fans out analysis work.

- A clear request proceeds directly to planning; an ambiguous request pauses using `interrupt()`.
- `MemorySaver` checkpoints execution. The application resumes using `Command(resume=...)` with the same `thread_id` and compiled graph/checkpointer.
- Optional plan approval gives users control before external retrieval.
- The documented search target is at least 15 unique postings, with no more than two broadening retries. An upstream failure with no results can bypass futile broadening.
- `InMemoryStore` supports user preferences across runs within the same process. This is distinct from thread checkpointing and is not durable across server restarts.

```mermaid
sequenceDiagram
    actor U as User
    participant UI as Streamlit
    participant G as LangGraph
    participant C as MemorySaver
    U->>UI: Engineer, Texas
    UI->>G: Invoke with thread_id
    G->>C: Checkpoint state at interrupt
    G-->>UI: Clarifying questions
    UI-->>U: Request discipline and city
    U->>UI: Software Engineer, Austin
    UI->>G: Command(resume=answers), same thread_id
    G->>C: Restore checkpoint
    G->>G: Resolve scope, plan, fetch, analyze
    G-->>UI: Structured market brief
    UI-->>U: Display and export report
```

*Conceptual sequence for the ambiguous-request path, with optional plan approval omitted.*

### Tool calling and parallel processing

The Adzuna client in [`tools/jobs_api.py`](tools/jobs_api.py) is exposed through the LangChain `search_adzuna_jobs` tool and bound to the model. The retrieval layer handles pagination, relevance filtering, deduplication and transient request failures. Search broadening and transport retries serve different purposes: one changes the query, the other handles request failures.

The graph dispatches unique postings in groups of 50 using `Send`. Skill extraction combines taxonomy matching and LLM assistance; the reducer accumulates worker results, and aggregation merges posting-ID sets to avoid double counting. Demand and compensation statistics are computed separately. This keeps skill extraction manageable for datasets exceeding 200 postings.

## Evidence and analytical methodology

| Dimension | Method |
|---|---|
| Demand | Count relevant unique postings, summarize recent activity and aggregate employers |
| Salary | Normalize pay periods to annual values, avoid mixing incompatible currencies, compute median and percentiles from usable observations |
| Disclosure | Report the proportion of postings with available salary data; distinguish predicted estimates from confirmed pay where possible |
| Skills | Normalize aliases (e.g. Postgres/PostgreSQL), count a skill once per posting, retain supporting IDs |

The middle 50% is the interval between the 25th and 75th percentiles. Missing salaries are not treated as zero. The report generator suppresses numerical salary recommendations when fewer than three valid observations are available.

### Confidence policy

Confidence is an evidence-volume heuristic enforced by Python in [`services/report_generator.py`](services/report_generator.py), not a calibrated probability of correctness.

| Confidence | Rule (evaluated in order) | Interpretation |
|---|---|---|
| High | Total >= 20 and supporting count >= 15 | Larger evidence base |
| Medium | Otherwise, total >= 10 and supporting count >= 6 | Partial evidence; interpret with caveats |
| Low | All remaining cases | Directional or insufficient evidence |

These thresholds balance usability against overconfidence in small samples. Supporting counts should refer to the actual claim, not automatically to the entire dataset. Evidence quality and representativeness remain separate considerations.

### Reading the evidence correctly

For example, the saved Bangalore run contains 27 analyzed postings, of which four mention SQL. The observed SQL frequency is therefore 4/27 (14.8%), not 27 supporting postings. Likewise, salary availability is not necessarily employer disclosure: the Austin sample includes 11 predicted salary entries. These distinctions matter when interpreting confidence labels and compensation recommendations.

### Hiring outlook

The report schema permits `Favourable`, `Competitive` or `Hard to fill`. The deterministic fallback uses posting volume and compensation coverage: fewer than 10 postings is classified as Hard to fill; at least 30 postings with sufficient disclosure (35% or higher, or unavailable disclosure metric) is classified as Favourable; other cases are Competitive. These are directional heuristics, not measurements of candidate availability or time-to-hire. Zero results may reflect API coverage or restrictive filters rather than genuine talent scarcity.

## Prompting and structured output

Prompts are maintained in [`agent/prompts.py`](agent/prompts.py), while [`agent/schemas.py`](agent/schemas.py) defines Pydantic output contracts. Separating instructions, orchestration and schemas makes the system easier to inspect and modify.

The final `MarketReport` contains:

| Section | Content |
|---|---|
| Summary | Concise interpretation of the observed market |
| Insights | Findings, confidence, supporting counts, evidence and sample posting IDs |
| Recommendations | Job title, annual salary band and relevant skills |
| Hiring outlook | One rating and its explanation |
| Run notes | Clarification questions, answers, analyzed count and assumptions |

The reporting layer applies confidence rules and checks salary and skill recommendations against computed results. Structured-output failures can trigger a repair attempt, alternate-provider fallback when configured, and finally a deterministic Pydantic report. JSON and Markdown represent the same report rather than independent generations.

## Sample runs

> [!NOTE]
> These are saved repository results, not a live market forecast. Fresh API runs may differ.

| Direct execution | Human-in-the-loop execution |
| :---: | :---: |
| **27 postings** | **15 postings** |
| Data Analyst · Bangalore | Software Engineer · Austin |
| No clarification required | Two clarification questions |
| [Read brief](samples/test_a_clear_report.md) | [Read brief](samples/test_b_ambiguous_report.md) |


| Metric | Clear request | Ambiguous request |
|---|---|---|
| Original request | Data Analyst, Bangalore | Engineer, Texas |
| Resolved scope | Data Analyst, Bangalore | Software Engineer, Austin TX |
| Clarification questions | 0 | 2 |
| Postings analyzed | 27 | 15 |
| Salary entries available | 12 (44.4%) | 15 (100%) |
| Annual median | INR 1,100,000 | USD 135,845.95 |
| Annual middle 50% | INR 712,500–1,425,000 | USD 117,247.67–187,155.16 |
| Outlook | Competitive | Competitive |
| Reports | [JSON](samples/test_a_clear_report.json) · [Markdown](samples/test_a_clear_report.md) | [JSON](samples/test_b_ambiguous_report.json) · [Markdown](samples/test_b_ambiguous_report.md) |

**Run A — direct execution:** The request specifies 2–4 years of experience, hybrid work and INR. The agent proceeds without clarification. SQL appears in 4 of the 27 postings, and Data Analysis appears in 9.

**Run B — human-in-the-loop:** The agent asks which engineering discipline and which Texas city to target. The answers are Software Engineer and Austin, TX. The saved run records one search-broadening attempt. Eleven of its 15 salary entries are Adzuna predictions, so the compensation range must not be interpreted as entirely employer-disclosed pay.

Both saved Markdown reports contain the execution notes and example posting identifiers. Inspect the corresponding JSON for machine-readable output.

## Robustness and failure handling

| Scenario | Design response |
|---|---|
| Vague request | Pause and collect clarifying answers before retrieval |
| Incomplete clarification | Preserve assumptions and avoid presenting inferred scope as confirmed |
| Few relevant postings | Broaden within the bounded retry budget, then report limited evidence |
| More than 200 postings | Parallel skill batches and ID-based merging |
| Missing or inconsistent salaries | Normalize usable values and suppress unsupported recommendations |
| API rate limits or timeouts | Request-level retries and diagnostics; continue with available evidence where possible |
| Invalid structured output | Repair, configured alternate provider, then deterministic fallback |
| No postings | Return an insufficient-evidence brief rather than invent market figures |

## Repository structure

```text
talent-market-scout/
├── app.py                 # Streamlit entry point
├── config.py              # Settings and logging
├── demo_runs.py           # CLI demonstrations
├── agent/
│   ├── graph.py           # Graph construction and routing
│   ├── nodes.py           # Workflow operations
│   ├── state.py           # Typed shared state and reducers
│   ├── prompts.py         # LLM instructions
│   └── schemas.py         # Pydantic contracts
├── tools/jobs_api.py      # Adzuna integration
├── services/             # Salary, skill and report analysis
├── ui/                   # Dashboard components and pages
├── samples/              # Saved JSON and Markdown reports
├── docs/                 # Architecture notes and demo script
├── tests/                # Automated tests
├── .github/workflows/    # CI workflow configuration
├── .env.example          # Credential template
└── requirements.txt      # Dependencies
```

## Implementation map

| Capability | Source to inspect |
|---|---|
| Typed graph and conditional routing | [graph.py](agent/graph.py) · [state.py](agent/state.py) |
| Clarification, plan approval and batch dispatch | [nodes.py](agent/nodes.py) |
| Model-bound jobs tool | [jobs_api.py](tools/jobs_api.py) |
| Prompt design and Pydantic contracts | [prompts.py](agent/prompts.py) · [schemas.py](agent/schemas.py) |
| Confidence and report fallback | [report_generator.py](services/report_generator.py) |
| User interface | [app.py](app.py) · [ui/](ui/) |
| Reproducible examples | [samples/](samples/) · [demo_runs.py](demo_runs.py) |
| Automated verification | [tests/](tests/) |
| Engineering rationale | [Technical write-up](docs/architecture_and_failures.md) |

## Requirement-to-implementation checklist

This is a navigation aid for reviewing the implementation, not a claim of independently certified test results.

| Requirement | Implementation evidence |
|---|---|
| Typed StateGraph and conditional edges | [Graph](agent/graph.py), [state](agent/state.py), [architecture](#architecture) |
| Clarification interrupt and same-thread resume | [Nodes](agent/nodes.py), [application](app.py), [ambiguous sample](samples/test_b_ambiguous_report.md) |
| Checkpointing | [Graph construction](agent/graph.py) |
| Model-bound jobs API tool | [Adzuna integration](tools/jobs_api.py), [nodes](agent/nodes.py) |
| Bounded search broadening | [Routing](agent/graph.py), [nodes](agent/nodes.py) |
| Batched analysis and structured brief | [Nodes](agent/nodes.py), [schemas](agent/schemas.py), [report generator](services/report_generator.py) |
| Clear and ambiguous examples in both formats | [Saved sample runs](#sample-runs) |
| Optional approval, parallel dispatch and preference memory | [Graph](agent/graph.py), [nodes](agent/nodes.py) |
| Setup and configuration | [Quick start](#quick-start), [.env.example](.env.example) |
| Design rationale and demonstration | [Write-up](docs/architecture_and_failures.md), [video](https://drive.google.com/file/d/1eaGSZtB-_1ulMgaOmcpmDo5IDu1wrijX/view?usp=sharing) |

## Testing and reviewer walkthrough

Run `python -m pytest -v` from the repository root. The [`tests/`](tests/) directory is the source of truth for automated coverage; live provider behavior should also be exercised separately.

For a quick functional review:

1. Launch the dashboard and submit a specific role/location. Confirm that clarification is skipped.
2. Submit Engineer, Texas. Answer the discipline and city questions; confirm that execution resumes rather than starting a new thread.
3. Enable plan approval and inspect the proposed search before allowing retrieval.
4. Inspect posting counts, salary coverage, skill evidence and run notes. Export both formats.
5. Review a sparse-data or API-failure scenario and confirm that uncertainty is visible.

See the [walkthrough script](docs/demo_walkthrough.md) and [architecture and failure-mode write-up](docs/architecture_and_failures.md) for design context.

### Expected behavior to verify

| Input or condition | Expected behavior |
|---|---|
| Data Analyst, Bangalore | Direct planning without clarification |
| Engineer, Texas | Pause for discipline and city; resume with answers |
| Plan approval enabled | Pause before fetching jobs |
| Insufficient relevant results | No more than two search-broadening attempts |
| More than 200 postings | Multiple skill-extraction batches merged by posting ID |
| Fewer than three usable salary observations | No numerical salary recommendation |
| Malformed model output | Repair or fallback to a structured report |

These are acceptance checks for a reviewer to execute, not recorded test-pass results.

## Known limitations and next steps

> [!WARNING]
> Job postings measure advertised demand, not candidate supply. Salary estimates and confidence labels must be interpreted with their evidence coverage.

- **Coverage:** Adzuna is a sample of advertised jobs, not a census of all vacancies. Query scope, pagination and provider coverage influence counts.
- **Skills:** Truncated descriptions and imperfect extraction can miss requirements or introduce false positives.
- **Compensation:** Estimated pay and inferred pay periods can bias statistics. Cross-currency observations are not converted using invented exchange rates.
- **Outlook:** Posting volume cannot establish candidate supply, applicant quality or actual hiring difficulty.
- **Grounding:** Schema validation does not prove factual accuracy. The current report code can retain model-provided IDs and uses representative IDs when exact claim matching is unavailable; claim-specific evidence and numerical assertions need stronger verification. Confidence counts may reflect the broader analyzed set rather than an individual skill.
- **Persistence:** In-memory checkpoints and preferences disappear on process restart.
- **Operations:** External service availability, quotas, latency and model changes affect execution.

Future work: durable SQLite/PostgreSQL checkpoint and preference storage; claim-level verification against posting IDs; separate predicted and employer-disclosed salary statistics; stronger relevance evaluation and regression fixtures; additional licensed job sources and candidate-supply signals.

## Technology stack

Python · LangGraph · LangChain · Google Gemini / OpenAI · Adzuna Jobs API · Pydantic · Streamlit · Plotly · pytest

## Security and responsible use

Use environment variables for credentials and keep secret files out of version control. Treat job advertisement text as external, untrusted data. Review the generated evidence and limitations before sharing recommendations with clients. This tool supports hiring research; it does not guarantee compensation levels or hiring outcomes.

---

<div align="center">

**Talent Market Scout AI** · Evidence first, recommendations second.

[Back to top](#talent-market-scout-ai) · [Live application](https://talent-market-scout-gdwzpghhaoraksqzmhxgjl.streamlit.app/) · [Video demonstration](https://drive.google.com/file/d/1eaGSZtB-_1ulMgaOmcpmDo5IDu1wrijX/view?usp=sharing)

</div>
