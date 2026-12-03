"""Live detail/list/summary prompts, executed against synthetic records only."""
import asyncio
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ams_api import load_web_config
from services.chat_orchestrator import run_chat_orchestrator
from services.conversation_store import ConversationStore, ReadResult
from services.read_only_planner import execute_analysis


async def evaluate():
    rows = [{"ticketNo": ticket, "description": description, "clientName": "Synthetic Client",
             "priority": "Medium", "status": "Created", "module": "SAP-AI",
             "createdname": "Synthetic Reporter", "createddate": "2026-12-03T12:44:16",
             "txnId": str(index), "remarks": "Investigation pending"}
            for index, (ticket, description) in enumerate([
                ("ATG2612111", "Joule icon missing in synthetic system"),
                ("ATG2612101", "Joule icon missing"),
            ])]
    cases = [
        ("first_details", "show me details of ATG2612111", 1, False),
        ("second_details", "show me details of ATG2612101", 1, False),
        ("repeated_details", "show me details of ATG2612111", 1, False),
        ("single_summary", "Summarize ticket ATG2612101 using its recorded details.", 1, True),
        ("ticket_list", "Show all tickets in SAP-AI.", 2, False),
        ("summary_followup", "Summarize these tickets based on their recorded details.", 2, True),
    ]
    passed = 0
    for name, question, expected, summary in cases:
        decision = None
        prior = ReadResult(ticket_ids=[row["ticketNo"] for row in rows]) if name == "summary_followup" else None
        if prior:
            ConversationStore().save("synthetic@neovatic.com", "presentation", prior)
        try:
            decision = await asyncio.wait_for(run_chat_orchestrator(
                question, conversation_result=prior.model_dump(mode="json") if prior else None,
            ), timeout=70)
            if decision.get("error") == "model_provider_unavailable":
                print(json.dumps({"case": name, "blocked": True, "reason": decision["error"]}), flush=True)
                return False
            assert decision["action"] == "QUERY_TICKETS", "wrong route"
            reply = await execute_analysis(decision["analysis_plan"], AsyncMock(), rows, "staff",
                                           email="synthetic@neovatic.com", session_id="presentation")
            if summary:
                assert "Ticket summary" in reply.response, "summary omitted"
                assert reply.data is None, "summary incorrectly returned ticket cards"
                assert reply.count == expected, "wrong summary scope"
            else:
                assert reply.data and len(reply.data) == expected, "missing full ticket records"
                assert all(row.get("txnId") is not None and row.get("reportedby") == "Synthetic Reporter" for row in reply.data), "missing fields"
            passed += 1
            print(json.dumps({"case": name, "passed": True}), flush=True)
        except Exception as error:
            print(json.dumps({"case": name, "passed": False, "reason": str(error)[:500], "decision": decision}), flush=True)
    print(json.dumps({"passed": passed, "total": len(cases)}), flush=True)
    return passed == len(cases)


def main():
    load_web_config()
    previous = os.environ.get("AMS_CONVERSATION_DB_PATH")
    try:
        with TemporaryDirectory(prefix="ams-presentation-eval-") as directory:
            os.environ["AMS_CONVERSATION_DB_PATH"] = str(Path(directory) / "conversations.db")
            return asyncio.run(evaluate())
    finally:
        if previous is None:
            os.environ.pop("AMS_CONVERSATION_DB_PATH", None)
        else:
            os.environ["AMS_CONVERSATION_DB_PATH"] = previous


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
