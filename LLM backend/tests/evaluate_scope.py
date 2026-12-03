"""Live model scope evaluation: synthetic 15K-row sets, locally executed answers.

Uses a temporary conversation database and never reads real AMS tickets.
Run from the backend directory: python -u tests/evaluate_scope.py
"""
import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ams_api import load_web_config
from services.chat_orchestrator import run_chat_orchestrator
from services.conversation_store import ConversationStore, ReadResult
from services.read_only_planner import AnalysisPlan, execute_analysis


async def evaluate():
    rows = [{"ticketNo": f"EVAL{2600000 + i}", "clientName": "Alpha" if i % 2 == 0 else "Beta",
             "status": "Closed" if i % 3 == 0 else "Assigned", "priority": "High" if i % 4 == 0 else "Low",
             "assigntogroup": "SAP-AI" if i % 2 == 0 else "SAP-MM"} for i in range(15515)]
    ids = [row["ticketNo"] for row in rows]
    email, session = "synthetic@neovatic.com", "compact-scope-evaluation"
    cases = [
        ("large_priority_followup", "Among these tickets, how many High priority tickets are still open?",
         None, sum(row["priority"] == "High" and row["status"] != "Closed" for row in rows)),
        ("named_set_followup", "How many Closed tickets are in the November result set?",
         "November", sum(row["status"] == "Closed" for row in rows[-5000:])),
        ("compound_followup", "Among these tickets, count High priority tickets, then count how many of that subset are Closed. Show both counts.",
         None, None),
        ("named_set_comparison", "Compare the November and October result sets by assignment group. Show each period's counts and the change from October to November.",
         "compare", None),
    ]
    passed = 0
    for name, question, named, expected in cases:
        original = ReadResult(ticket_ids=ids, examined_count=len(ids),
                              named_sets={"November": ids[-5000:], "October": ids[:4000]},
                              ambiguous=named == "compare")
        ConversationStore().save(email, session, original)
        try:
            decision = await asyncio.wait_for(run_chat_orchestrator(
                question, conversation_result=original.model_dump(mode="json"),
            ), timeout=70)
            if decision.get("error") == "model_provider_unavailable":
                print(json.dumps({"case": name, "blocked": True, "reason": decision["error"]}), flush=True)
                return False
            plan = AnalysisPlan.model_validate(decision.get("analysis_plan"))
            roots = [step for step in plan.steps if not step.source and step.operation != "compare"]
            assert roots and all(step.scope == "previous" for step in roots), "lost previous scope"
            if named == "November":
                assert any(step.previous_set == "November" for step in roots), "lost named set"
            reply = await execute_analysis(plan.model_dump(mode="json"), AsyncMock(), rows, "staff",
                                           email=email, session_id=session)
            assert reply.success, "execution failed"
            if expected is not None:
                assert reply.count == expected, f"wrong count: {reply.count} vs {expected}"
            elif named == "compare":
                assert {step.previous_set for step in roots} == {"November", "October"}, "wrong comparison populations"
                assert "+500" in reply.response and "2500" in reply.response and "2000" in reply.response, "wrong group differences"
            else:
                high = sum(row["priority"] == "High" for row in rows)
                closed_high = sum(row["priority"] == "High" and row["status"] == "Closed" for row in rows)
                assert str(high) in reply.response and str(closed_high) in reply.response, "wrong compound counts"
            passed += 1
            print(json.dumps({"case": name, "passed": True, "accessible_tickets": len(rows)}), flush=True)
        except Exception as error:
            print(json.dumps({"case": name, "passed": False, "reason": str(error)[:500]}), flush=True)
    print(json.dumps({"passed": passed, "total": len(cases)}), flush=True)
    return passed == len(cases)


def main():
    load_web_config()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # Override after loading configuration; restore even if the evaluation fails.
    previous = os.environ.get("AMS_CONVERSATION_DB_PATH")
    try:
        with TemporaryDirectory(prefix="ams-scope-eval-") as directory:
            os.environ["AMS_CONVERSATION_DB_PATH"] = str(Path(directory) / "conversations.db")
            return asyncio.run(evaluate())
    finally:
        if previous is None:
            os.environ.pop("AMS_CONVERSATION_DB_PATH", None)
        else:
            os.environ["AMS_CONVERSATION_DB_PATH"] = previous


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
