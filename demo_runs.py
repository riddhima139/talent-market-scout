"""Live demonstration script for Test A (Clear) and Test B (Ambiguous HITL)."""

from __future__ import annotations

import json
from pathlib import Path
from langgraph.types import Command

from agent.graph import build_graph, get_checkpointer
from config import setup_logging

setup_logging("INFO")


def run_test_a() -> None:
    """Run Test A: a clear hiring request that skips HITL clarification."""
    print("\n" + "=" * 70)
    print("TEST A — CLEAR REQUEST (Data Analyst | Bangalore | 2-4 years)")
    print("=" * 70)

    graph = build_graph(get_checkpointer())
    config = {"configurable": {"thread_id": "demo-test-a-clear"}}
    initial_state = {
        "role": "Data Analyst",
        "location": "Bangalore",
        "experience": "2-4 years",
        "work_mode": "Hybrid",
        "currency": "INR",
    }

    nodes_visited: list[str] = []
    for event in graph.stream(initial_state, config=config, stream_mode="updates"):
        for node_name in event.keys():
            if node_name != "__interrupt__":
                nodes_visited.append(node_name)
                print(f"  -> Executed node: {node_name}")

    snapshot = graph.get_state(config)
    state = snapshot.values
    print(f"\nExecution path: {' -> '.join(nodes_visited)}")
    print(f"Paused at interrupt?: {bool(snapshot.next)}")
    print(f"Clarification required: {state.get('clarification_required')}")
    print(f"Retry count: {state.get('retry_count')}")
    print(f"Unique postings analyzed: {len(state.get('job_postings', []))}")

    report = state.get("final_report")
    if report:
        print(f"Hiring outlook: {report['hiring_outlook']['rating']} — {report['hiring_outlook']['reason']}")
        print(f"Summary: {report['summary']}")
        samples_dir = Path("samples")
        samples_dir.mkdir(exist_ok=True)
        (samples_dir / "test_a_clear_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        (samples_dir / "test_a_clear_report.md").write_text(state.get("markdown_report", ""), encoding="utf-8")
    else:
        print("Errors:", state.get("error_messages"))


def run_test_b() -> None:
    """Run Test B: an ambiguous hiring request that pauses via interrupt() and resumes."""
    print("\n" + "=" * 70)
    print("TEST B — AMBIGUOUS REQUEST (Engineer | Texas) + HITL RESUME")
    print("=" * 70)

    graph = build_graph(get_checkpointer())
    thread_id = "demo-test-b-ambiguous"
    config = {"configurable": {"thread_id": thread_id}}
    initial_state = {
        "role": "Engineer",
        "location": "Texas",
        "experience": "Mid-level",
        "work_mode": "Any",
        "currency": "USD",
    }

    print("\n[Phase 1: Initial run until interrupt()]")
    nodes_before_pause: list[str] = []
    for event in graph.stream(initial_state, config=config, stream_mode="updates"):
        for node_name in event.keys():
            if node_name != "__interrupt__":
                nodes_before_pause.append(node_name)
                print(f"  -> Executed node: {node_name}")

    snapshot = graph.get_state(config)
    print(f"\nPaused at node(s): {snapshot.next}")
    if not snapshot.next:
        print("Graph did not pause (likely due to an upstream error):", snapshot.values.get("error_messages"))
        return

    questions: list[str] = []
    if snapshot.tasks and snapshot.tasks[0].interrupts:
        payload = snapshot.tasks[0].interrupts[0].value
        questions = payload.get("questions", [])
        print(f"Interrupt reasoning: {payload.get('reasoning')}")
        print("Clarification questions generated:")
        for i, q in enumerate(questions, 1):
            print(f"  Q{i}: {q}")

    # Build answers matching the user's specification (Software Engineer, Austin)
    answers: dict[str, str] = {}
    for q in questions:
        ql = q.lower()
        if "location" in ql or "city" in ql or "where" in ql or "texas" in ql:
            answers[q] = "Austin, TX"
        elif "role" in ql or "type" in ql or "discipline" in ql or "engineer" in ql or "special" in ql:
            answers[q] = "Software Engineer"
        else:
            answers[q] = "Software Engineer in Austin, TX"

    print("\n[Phase 2: Resuming with Command(resume=...) on same thread_id]")
    print("User answers:", json.dumps(answers, indent=2))

    nodes_after_resume: list[str] = []
    for event in graph.stream(Command(resume=answers), config=config, stream_mode="updates"):
        for node_name in event.keys():
            if node_name != "__interrupt__":
                nodes_after_resume.append(node_name)
                print(f"  -> Executed node: {node_name}")

    final_snapshot = graph.get_state(config)
    state = final_snapshot.values
    print(f"\nResumed path: {' -> '.join(nodes_after_resume)}")
    print(f"Preserved original role in state: {state.get('role')!r}, currency: {state.get('currency')!r}")
    print(f"Clarification answers stored: {state.get('clarification_answers')}")
    print(f"Retry count: {state.get('retry_count')}")
    print(f"Unique postings analyzed: {len(state.get('job_postings', []))}")

    report = state.get("final_report")
    if report:
        print(f"Hiring outlook: {report['hiring_outlook']['rating']} — {report['hiring_outlook']['reason']}")
        print(f"Summary: {report['summary']}")
        samples_dir = Path("samples")
        samples_dir.mkdir(exist_ok=True)
        (samples_dir / "test_b_ambiguous_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        (samples_dir / "test_b_ambiguous_report.md").write_text(state.get("markdown_report", ""), encoding="utf-8")
    else:
        print("Errors:", state.get("error_messages"))


if __name__ == "__main__":
    run_test_a()
    run_test_b()
