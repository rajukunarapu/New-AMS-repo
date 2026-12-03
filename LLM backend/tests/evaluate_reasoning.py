"""Provider-backed reasoning checks with synthetic tickets and executed numeric answers."""
import asyncio
import json
import math
import sys
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ams_api import load_web_config
from services.chat_orchestrator import run_chat_orchestrator
from services.read_only_planner import execute_analysis
from services.tabular_analysis import profile_records

ROWS = [
    {"ticketNo": "EVAL2600001", "clientName": "Alpha", "module": "SAP-MM",
     "status": "Closed", "priority": "High", "name": "Assignee X", "resolvedByName": "Resolver A",
     "createddate": "2026-11-01", "closedondate": "2026-11-03", "resolvedon": "2026-11-03"},
    {"ticketNo": "EVAL2600002", "clientName": "Alpha", "module": "SAP-MM",
     "status": "Assigned", "priority": "High", "name": "Assignee X",
     "createddate": "2026-11-01"},
    {"ticketNo": "EVAL2600003", "clientName": "Beta", "module": "SAP-AI",
     "status": "Closed", "priority": "High", "name": "Assignee Y", "resolvedByName": "Resolver B",
     "createddate": "2026-11-01", "closedondate": "2026-11-02", "resolvedon": "2026-11-02"},
    {"ticketNo": "EVAL2600004", "clientName": "Beta", "module": "SAP-AI",
     "status": "Closed", "priority": "Low", "name": "Assignee X", "resolvedByName": "Resolver A",
     "createddate": "2026-11-01", "closedondate": "2026-11-05", "resolvedon": "2026-11-05"},
]

CASES = [
    ("ticket_lifetime", "How many calendar days did EVAL2600001 last from creation to closure? Show the ticket reference and duration.", "duration"),
    ("fastest_resolver", "Who resolves High priority tickets fastest by mean elapsed resolution time? Show measured case counts and distinguish the resolver from current assignee.", "resolver"),
    ("closure_percentage", "Within each client, what percentage of tickets are closed? Include both closed counts and total counts.", "percentage"),
    ("median_lifetime", "For each client, show the median elapsed days from report to recorded closure. Exclude missing measurements and report how many were measured.", "median"),
    ("workload_share", "What share of all current assignments does each consultant hold? Show assigned counts and percentages.", "share"),
    ("customer_acknowledgment", "Calculate the elapsed hours from creation to customer acknowledgment for each ticket, and say where acknowledgment evidence is missing.", "missing"),
    ("conditional_duration", "Count tickets whose recorded creation-to-closure duration exceeded two calendar days. Separately count tickets with no measurable closure duration. Use the full population, not only closed tickets.", "conditional"),
    ("high_priority_denominator", "What percentage of High priority tickets are Closed? Use all High priority tickets as the denominator, including those still open. Show numerator and denominator.", "high_percentage"),
    ("client_duration_comparison", "For each client compare mean and median calendar days from report to recorded closure, include measured counts, and exclude missing durations from both calculations.", "median"),
    ("negated_closed_condition", "What percentage of all tickets have not reached Closed status? Include the count and keep all tickets in the denominator.", "not_closed"),
]


def check_result(kind, results):
    rows = [row for result in results for row in result["rows"]]
    def has_number(row, expected):
        return any(type(value) in (int, float) and math.isclose(value, expected, abs_tol=0.01) for value in row.values())
    if kind == "duration":
        assert any(has_number(row, 2) for row in rows), "wrong elapsed duration"
    elif kind == "resolver":
        assert rows and "Resolver B" in rows[0].values(), "wrong fastest resolver"
        assert has_number(rows[0], 1), "wrong measured performance"
    elif kind == "percentage":
        assert any("Alpha" in row.values() and has_number(row, 50) for row in rows), "wrong Alpha denominator"
        assert any("Beta" in row.values() and has_number(row, 100) for row in rows), "wrong Beta denominator"
    elif kind == "median":
        assert any("Alpha" in row.values() and has_number(row, 2) for row in rows), "wrong Alpha median"
        assert any("Beta" in row.values() and has_number(row, 2.5) for row in rows), "wrong Beta median"
    elif kind == "share":
        assert any("Assignee X" in row.values() and has_number(row, 75) for row in rows), "wrong assignment share"
        assert any("Assignee Y" in row.values() and has_number(row, 25) for row in rows), "wrong assignment share"
    elif kind == "conditional":
        assert rows and sum(has_number(row, 1) for row in rows) >= 1, "wrong conditional count"
        assert sum(type(value) in (int, float) and value == 1 for row in rows for value in row.values()) >= 2, "missing or wrong unmeasured count"
    elif kind == "high_percentage":
        assert any(has_number(row, 66.6667) for row in rows), "wrong priority denominator"
        assert any(has_number(row, 2) and has_number(row, 3) for row in rows), "missing numerator or denominator"
    elif kind == "not_closed":
        assert any(has_number(row, 25) for row in rows), "wrong negated condition percentage"
    else:
        assert any(coverage.get("missing") == 4 for result in results for coverage in result["coverage"]), "missing evidence was not reported"


async def main():
    load_web_config()
    passed = 0
    for name, question, kind in CASES:
        decision = None
        try:
            decision = await asyncio.wait_for(run_chat_orchestrator(
                question, user_email="evaluation@neovatic.com",
                resource_observations={"profile": profile_records(ROWS), "source": "synthetic evaluator fixture"},
            ), timeout=60)
            if decision.get("error") == "model_provider_unavailable":
                print(json.dumps({"case": name, "blocked": True, "reason": "model_provider_unavailable",
                                  "passed": passed, "total": len(CASES)}))
                return False
            assert decision.get("action") == "QUERY_TICKETS", "wrong routing action"
            result = await execute_analysis(decision["analysis_plan"], AsyncMock(), ROWS, "staff")
            assert result.analysis_result, "no general analysis was executed"
            check_result(kind, result.analysis_result)
            passed += 1
            print(json.dumps({"case": name, "passed": True}))
        except Exception as error:
            print(json.dumps({"case": name, "passed": False, "reason": str(error)[:600], "plan": decision}))
    print(json.dumps({"passed": passed, "total": len(CASES)}))
    return passed == len(CASES)


if __name__ == "__main__":
    raise SystemExit(0 if asyncio.run(main()) else 1)
