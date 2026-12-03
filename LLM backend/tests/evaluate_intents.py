"""Repeatable provider-backed intent evaluation using synthetic conversation context.

Run from the backend directory with: python tests/evaluate_intents.py
No AMS records are sent. Exit status is nonzero if a case fails.
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ams_api import load_web_config
from services.chat_orchestrator import run_chat_orchestrator
from services.read_only_planner import AnalysisPlan

CASES = [
    {
        "name": "ticket_list",
        "question": "Show all tickets reported last month.",
        "operations": ["list"],
    },
    {
        "name": "simple_count",
        "question": "How many open High priority tickets are there?",
        "operations": ["count"],
        "priority": "High",
    },
    {
        "name": "assignment_ranking",
        "question": "Who is the consultant who got assigned to the most number of tickets?",
        "operations": ["assignments"],
    },
    {
        "name": "priority_refinement",
        "question": "Among these who got high priority tickets assigned?",
        "operations": ["assignments"],
        "previous": True,
        "priority": "High",
    },
    {
        "name": "period_comparison",
        "question": "Compare tickets reported last month with the month before, grouped by assignment group. Show both counts and the change.",
        "operations": ["breakdown", "compare"],
    },
    {
        "name": "customer_waiting_evidence",
        "question": "Among High and Very High priority tickets awaiting customer input, what request is recorded in the workflow? Include ticket IDs and timestamps where available.",
        "operations": ["workflow"],
        "status": "waiting_for_customer",
    },
    {
        "name": "unavailable_fact",
        "question": "Rank consultants by open ticket assignments and tell me whether the busiest one is available today.",
        "operations": ["assignments", "unavailable"],
    },
    {
        "name": "independent_historical_search",
        "question": "For SAP MM issues reported last month, find similar closed cases and show their documented resolutions.",
        "operations": ["similar", "workflow"],
    },
    {"name": "greeting", "question": "Hello, how can you help me?", "action": "CONVERSATIONAL"},
    {"name": "draft_creation", "question": "Please create a ticket for SAP login failing with a timeout.", "action": "CREATE_TICKET"},
]


async def evaluate():
    load_web_config()
    passed = 0
    for case in CASES:
        context = {
            "kind": "assignments", "ticket_ids": ["TEST2600001", "TEST2600002"],
            "named_sets": {}, "filters": {}, "missing": [], "ambiguous": False,
        } if case.get("previous") else None
        try:
            decision = await asyncio.wait_for(run_chat_orchestrator(
                case["question"], user_email="evaluation@neovatic.com", conversation_result=context,
            ), timeout=45)
            if decision.get("error") == "model_provider_unavailable":
                print(json.dumps({"case": case["name"], "blocked": True, "reason": "model_provider_unavailable",
                                  "passed": passed, "total": len(CASES)}))
                return False
            if case.get("action"):
                assert decision.get("action") == case["action"], "wrong action"
                passed += 1
                print(json.dumps({"case": case["name"], "passed": True}))
                continue
            plan = AnalysisPlan.model_validate(decision.get("analysis_plan"))
            operations = {step.operation for step in plan.steps}
            if any(step.operation == "records" and step.field == "assignee" for step in plan.steps):
                operations.add("assignments")
            assert set(case["operations"]).issubset(operations), "missing operation"
            if case.get("previous"):
                assert any(step.scope == "previous" for step in plan.steps), "lost previous scope"
            if case.get("priority"):
                assert any(step.priority == case["priority"] for step in plan.steps), "lost priority"
            if case.get("status"):
                assert any(step.status == case["status"] for step in plan.steps), "lost status"
            if "compare" in operations:
                windows = {(step.start, step.end) for step in plan.steps if step.operation == "breakdown"}
                assert len(windows) == 2 and all(start and end for start, end in windows), "missing comparison windows"
            if case["name"] == "independent_historical_search":
                assert all(step.scope == "available" for step in plan.steps), "inherited unrelated scope"
            passed += 1
            print(json.dumps({"case": case["name"], "passed": True}))
        except Exception as error:
            print(json.dumps({"case": case["name"], "passed": False, "reason": type(error).__name__,
                              "detail": str(error)[:800], "decision": decision if "decision" in locals() else None}))
    print(json.dumps({"passed": passed, "total": len(CASES)}))
    return passed == len(CASES)


if __name__ == "__main__":
    raise SystemExit(0 if asyncio.run(evaluate()) else 1)
