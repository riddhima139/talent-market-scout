# 2–3 Minute Demo Walkthrough Guide — Talent Market Scout AI

## Setup Before Recording
1. Ensure `.env` has valid `GEMINI_API_KEY` (or `OPENAI_API_KEY`), `ADZUNA_APP_ID`, and `ADZUNA_APP_KEY`.
2. Start Streamlit locally (`streamlit run app.py` → `http://localhost:8501`) or open the live deployment: https://talent-market-scout-gdwzpghhaoraksqzmhxgjl.streamlit.app/

---

## Minute 0:00 – 0:35 | Architecture & Clear Request (Test A)
- **Show `New Market Analysis` Page:** Point out the 8-page SaaS navigation sidebar and LangGraph `InMemoryStore` pre-filled defaults (currency & work mode).
- **Enter Clear Request:**
  - Job Title: `Data Analyst`
  - Location: `Bangalore`
  - Experience Level: `Mid-level (2-4 years)`
  - Work Mode: `Hybrid`
  - Preferred Currency: `INR`
- **Click "Generate Market Intelligence Report":** Highlight that `assess_clarity_node` assesses the role and city as clear, so `route_after_clarity` **skips `clarification_node`** and routes straight through Search Planning → Adzuna `@tool` Fetch → Parallel `Send` Skill Batches → Market Analysis → Grounded Report Generation.

## Minute 0:35 – 1:25 | Dashboard & Report Inspection
- **Show `Overview`, `Salary Intelligence`, and `Skill Intelligence` Pages:**
  - Walk through the KPI cards (Total Postings, Median Salary, 25th–75th Range, Salary Disclosed %, Hiring Outlook).
  - Hover over the **Plotly Skill Frequency** and **Annual Salary Distribution** charts.
  - Open `AI Insights & Recommendations` to show deterministic `High`/`Medium`/`Low` confidence tags and posting-count traceability.
- **Show `Reports & History` Page:**
  - Show Executive Summary, Recommendations, Hiring Outlook (noting demand vs. candidate supply caveat), and **Download JSON / Download Markdown**.

## Minute 1:25 – 2:30 | Ambiguous Request & HITL `interrupt()` (Test B)
- **Navigate to `New Market Analysis`:** Explain that each new run gets a fresh `thread_id` while `InMemoryStore` remembers preferred defaults across runs.
- **Enter Ambiguous Request:**
  - Job Title: `Engineer`
  - Location: `Texas`
- **Click "Generate Market Intelligence Report":**
  - Show that `route_after_clarity` routes to `clarification_node`, which **pauses via `interrupt()`** and displays 2 targeted questions.
  - Explain: *"The graph state is checkpointed in `MemorySaver` under this `thread_id`—nothing is restarted."*
- **Answer Questions & Click "Continue Analysis":**
  - Q1: `Software Engineer`
  - Q2: `Austin, TX`
  - Show `Command(resume=answers)` resuming the exact same `thread_id`, broadening if `< 15` postings, fanning out skill batches with `Send`, and producing the Austin Software Engineer Market Brief (with Q&A recorded in **Run Notes**).

## Minute 2:30 – 2:50 | Engineering & Tests Wrap-Up
- Briefly mention the automated `pytest` suite covering API timeouts/429s/500s, hourly/monthly salary conversions, >200-posting `Send` batch merging, LLM retry/fallback handling, `Store` preference persistence, and HITL state preservation.
