"""Batched skill extraction, LLM-assisted discovery, alias normalization, and traceability."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import Any, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from config import get_logger

logger = get_logger(__name__)

# Canonical skill -> regex patterns (technical + non-technical taxonomy).
SKILL_PATTERNS: dict[str, list[str]] = {
    # Programming & Query Languages
    "Python": [r"\bpython\b", r"\bpy\b"],
    "Java": [r"\bjava\b"],
    "JavaScript": [r"\bjavascript\b", r"\bjs\b"],
    "TypeScript": [r"\btypescript\b", r"\bts\b"],
    "Go": [r"\bgolang\b", r"\bgo\b"],
    "C++": [r"\bc\+\+\b", r"\bcpp\b"],
    "C#": [r"\bc\#\b", r"\bcsharp\b"],
    "SQL": [r"\bsql\b"],
    # Databases
    "PostgreSQL": [r"\bpostgres(?:ql)?\b"],
    "MySQL": [r"\bmysql\b"],
    "MongoDB": [r"\bmongodb\b", r"\bmongo\b"],
    "Redis": [r"\bredis\b"],
    # Cloud & DevOps
    "AWS": [r"\baws\b", r"\bamazon web services\b"],
    "Azure": [r"\bazure\b"],
    "GCP": [r"\bgcp\b", r"\bgoogle cloud\b"],
    "Docker": [r"\bdocker\b"],
    "Kubernetes": [r"\bkubernetes\b", r"\bk8s\b"],
    "Terraform": [r"\bterraform\b"],
    "CI/CD": [r"\bci/cd\b", r"\bcicd\b", r"\bgithub actions\b", r"\bjenkins\b"],
    "Git": [r"\bgit\b"],
    "Linux": [r"\blinux\b"],
    # Frameworks & APIs
    "FastAPI": [r"\bfastapi\b"],
    "Django": [r"\bdjango\b"],
    "Flask": [r"\bflask\b"],
    "React": [r"\breact(?:\.?js)?\b"],
    "Node.js": [r"\bnode(?:\.?js)?\b"],
    "GraphQL": [r"\bgraphql\b"],
    "REST APIs": [r"\brest(?:ful)?\s*apis?\b", r"\brest\b"],
    # Data & AI
    "Kafka": [r"\bkafka\b"],
    "Spark": [r"\b(?:apache\s+)?spark\b", r"\bpyspark\b"],
    "Airflow": [r"\bairflow\b"],
    "Snowflake": [r"\bsnowflake\b"],
    "Tableau": [r"\btableau\b"],
    "Power BI": [r"\bpower\s*bi\b"],
    "Excel": [r"\bexcel\b"],
    "Machine Learning": [r"\bmachine learning\b", r"\bml\b"],
    "PyTorch": [r"\bpytorch\b"],
    "TensorFlow": [r"\btensorflow\b"],
    "LangChain": [r"\blangchain\b"],
    "LangGraph": [r"\blanggraph\b"],
    "LLM / GenAI": [r"\bllms?\b", r"\bgenerative ai\b", r"\bgenai\b"],
    # Non-technical / Soft skills
    "Communication": [r"\bcommunication\b", r"\bwritten and verbal\b"],
    "Leadership": [r"\bleadership\b", r"\bmentor(?:ing|ship)?\b"],
    "Agile / Scrum": [r"\bagile\b", r"\bscrum\b"],
    "Stakeholder Management": [r"\bstakeholder management\b", r"\bstakeholders?\b"],
    "Problem Solving": [r"\bproblem[- ]solving\b"],
    "Project Management": [r"\bproject management\b"],
}

# Canonical alias map for normalizing LLM-extracted or free-text skill strings.
SKILL_ALIASES: dict[str, str] = {
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "pg": "PostgreSQL",
    "py": "Python",
    "python": "Python",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "amazon web services": "AWS",
    "aws": "AWS",
    "google cloud": "GCP",
    "google cloud platform": "GCP",
    "gcp": "GCP",
    "azure": "Azure",
    "microsoft azure": "Azure",
    "reactjs": "React",
    "react.js": "React",
    "react": "React",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "golang": "Go",
    "go": "Go",
    "cpp": "C++",
    "c++": "C++",
    "csharp": "C#",
    "c#": "C#",
    "cicd": "CI/CD",
    "ci/cd": "CI/CD",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "genai": "LLM / GenAI",
    "generative ai": "LLM / GenAI",
    "llm": "LLM / GenAI",
    "llms": "LLM / GenAI",
    "agile": "Agile / Scrum",
    "scrum": "Agile / Scrum",
    "powerbi": "Power BI",
    "power bi": "Power BI",
    "communication": "Communication",
    "leadership": "Leadership",
    "problem solving": "Problem Solving",
    "problem-solving": "Problem Solving",
    "project management": "Project Management",
    "stakeholder management": "Stakeholder Management",
}

_CANONICAL_LOOKUP: dict[str, str] = {name.lower(): name for name in SKILL_PATTERNS}

_COMPILED_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    skill: [re.compile(pat, re.IGNORECASE) for pat in patterns]
    for skill, patterns in SKILL_PATTERNS.items()
}


class PostingSkillsItem(BaseModel):
    """Skills extracted by the LLM for a single posting."""

    job_id: str
    skills: list[str] = Field(default_factory=list)


class BatchSkillExtraction(BaseModel):
    """Structured LLM output for a batch of job postings."""

    items: list[PostingSkillsItem] = Field(default_factory=list)


def normalize_skill_name(raw_skill: str) -> Optional[str]:
    """Normalize a raw skill string to its canonical taxonomy name, or title-case if valid."""
    cleaned = re.sub(r"\s+", " ", raw_skill.strip())
    if not cleaned or len(cleaned) > 40:
        return None
    lower = cleaned.lower()
    if lower in SKILL_ALIASES:
        return SKILL_ALIASES[lower]
    if lower in _CANONICAL_LOOKUP:
        return _CANONICAL_LOOKUP[lower]
    # Only accept additional LLM-discovered skills that look like real multi-char terms.
    if len(cleaned) < 2 or lower in {"and", "the", "with", "experience", "team", "work", "skills"}:
        return None
    return cleaned


def extract_skills_from_posting(posting: dict[str, Any]) -> set[str]:
    """Extract canonical skills from a single posting using taxonomy regex (counted once per posting)."""
    text = f"{posting.get('title') or ''} {posting.get('description') or ''}"
    found: set[str] = set()
    for skill, compiled_list in _COMPILED_PATTERNS.items():
        if any(pattern.search(text) for pattern in compiled_list):
            found.add(skill)
    return found


def extract_batch_skills_with_llm(
    batch: list[dict[str, Any]],
    llm: Any,
) -> dict[str, set[str]]:
    """Optionally use an LLM to extract skills per posting in a batch, normalized in Python."""
    if llm is None or not batch:
        return {}

    compact_batch = [
        {
            "job_id": str(job.get("job_id") or idx),
            "title": (job.get("title") or "")[:140],
            "description": (job.get("description") or "")[:800],
        }
        for idx, job in enumerate(batch)
    ]

    try:
        structured_llm = llm.with_structured_output(BatchSkillExtraction)
        result = structured_llm.invoke(
            [
                SystemMessage(
                    content=(
                        "Extract concrete technical, domain, and soft skills explicitly mentioned in each job posting. "
                        "Preserve each posting's exact `job_id`. Normalize common shorthand (e.g., 'Postgres' -> 'PostgreSQL', "
                        "'k8s' -> 'Kubernetes', 'React.js' -> 'React'). Works for both tech and non-tech roles "
                        "(e.g., HIPAA, EHR, GAAP, Salesforce, Communication, Leadership). Never invent skills absent from the text."
                    )
                ),
                HumanMessage(content=json.dumps(compact_batch)),
            ]
        )
        extracted: dict[str, set[str]] = defaultdict(set)
        for item in result.items:
            for raw_skill in item.skills:
                canonical = normalize_skill_name(raw_skill)
                if canonical:
                    extracted[item.job_id].add(canonical)
        return extracted
    except Exception as exc:
        logger.warning("LLM batch skill extraction failed; falling back to taxonomy regex: %s", exc)
        return {}


def extract_skill_batch(
    batch: list[dict[str, Any]],
    llm: Optional[Any] = None,
) -> dict[str, set[str]]:
    """Extract canonical skill -> set[posting_id] for a single batch of postings."""
    skill_to_ids: dict[str, set[str]] = defaultdict(set)
    llm_batch_skills = extract_batch_skills_with_llm(batch, llm) if llm is not None else {}

    for idx, posting in enumerate(batch):
        jid = str(posting.get("job_id") or f"idx-{idx}")
        combined_skills = extract_skills_from_posting(posting)
        combined_skills.update(llm_batch_skills.get(jid, set()))

        for skill in combined_skills:
            skill_to_ids[skill].add(jid)
    return skill_to_ids


def merge_skill_batches(
    batch_maps: list[dict[str, Any]],
    total_postings: int,
    top_n: int = 15,
) -> dict[str, Any]:
    """Merge per-batch {skill: iterable[job_id]} maps into deduplicated top_skills."""
    if total_postings <= 0:
        return {
            "total_postings_analyzed": 0,
            "batches_processed": 0,
            "top_skills": [],
        }

    skill_to_posting_ids: dict[str, set[str]] = defaultdict(set)
    for batch_map in batch_maps:
        for skill, pids in batch_map.items():
            canonical = normalize_skill_name(skill) or skill
            for pid in pids:
                skill_to_posting_ids[canonical].add(str(pid))

    sorted_skills = sorted(
        skill_to_posting_ids.items(),
        key=lambda kv: (-len(kv[1]), kv[0]),
    )[:top_n]

    top_skills = [
        {
            "skill": skill,
            "posting_count": len(pids),
            "percentage": round((len(pids) / total_postings) * 100.0, 1),
            "posting_ids": sorted(pids),
        }
        for skill, pids in sorted_skills
    ]

    return {
        "total_postings_analyzed": total_postings,
        "batches_processed": len(batch_maps),
        "top_skills": top_skills,
    }


def analyze_skills(
    postings: list[dict[str, Any]],
    batch_size: int = 50,
    top_n: int = 15,
    llm: Optional[Any] = None,
) -> dict[str, Any]:
    """Count skill demand across postings in batches, preserving unique posting IDs."""
    # Deduplicate input postings by job_id first to prevent double counting.
    unique_postings: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, job in enumerate(postings):
        jid = str(job.get("job_id") or f"idx-{idx}")
        if jid in seen_ids:
            continue
        seen_ids.add(jid)
        unique_postings.append({**job, "job_id": jid})

    total = len(unique_postings)
    if total == 0:
        return {
            "total_postings_analyzed": 0,
            "batches_processed": 0,
            "top_skills": [],
        }

    effective_batch_size = max(1, batch_size)
    batch_maps: list[dict[str, set[str]]] = []

    for start in range(0, total, effective_batch_size):
        batch = unique_postings[start : start + effective_batch_size]
        batch_maps.append(extract_skill_batch(batch, llm=llm))

    return merge_skill_batches(batch_maps, total_postings=total, top_n=top_n)
