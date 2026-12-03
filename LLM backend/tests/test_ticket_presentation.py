import asyncio
import copy
import json
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from models.schemas import ChatRequest
from services import chat_orchestrator, chat_service, read_only_planner
from services.conversation_store import ConversationStore
from services.ticket_presentation import enforce_presentation, requested_presentation


TICKET = {
    "ticketNo": "ATG2612101", "description": "Joule icon missing", "clientName": "ATG",
    "status": "Created", "priority": "Medium", "typeofTicket": "Incident", "module": "SAP-AI",
    "createdname": "Recorded Reporter", "createdEmails": "reporter@example.com",
    "createddate": "2026-12-03T12:44:16", "txnId": "44394", "ams": "AMS",
    "remarks": "Investigation is pending", "customRecordedField": "Preserved evidence",
}


@pytest.mark.parametrize("operation", ["list", "details", "records"])
@pytest.mark.parametrize("ticket", ["ATG2612111", "ATG2612101"])
def test_detail_prompts_always_return_full_record(operation, ticket, monkeypatch):
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    row = {**TICKET, "ticketNo": ticket}
    step = {"operation": operation, "ticket": ticket}
    if operation == "records":
        step["field"] = "descriptionofTicket"
    model = AsyncMock(return_value=json.dumps({"action": "QUERY_TICKETS", "analysis_plan": {"steps": [step]}}))
    monkeypatch.setattr(chat_orchestrator, "_call_llm", model)
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(return_value=("staff@neovatic.com", "staff", [row])))
    reply = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="staff@neovatic.com", Bearer="test", session_id="details", message=f"show me details of {ticket}",
    )))
    assert reply.success and reply.count == 1 and len(reply.data) == 1
    assert reply.data[0]["ticketNo"] == ticket
    assert reply.data[0]["priority"] == "Medium"
    assert reply.data[0]["createdEmails"] == "reporter@example.com"
    assert reply.data[0]["txnId"] == "44394"
    assert reply.data[0]["customRecordedField"] == "Preserved evidence"
    assert "**descriptionofTicket**" not in reply.response


def test_summary_repairs_description_only_plan_and_returns_text_only(monkeypatch):
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    model = AsyncMock(return_value=json.dumps({"action": "QUERY_TICKETS", "analysis_plan": {
        "requirements": ["Summarize the ticket"], "steps": [
            {"operation": "records", "field": "descriptionofTicket", "ticket": TICKET["ticketNo"], "answers": [1]},
        ],
    }}))
    monkeypatch.setattr(chat_orchestrator, "_call_llm", model)
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(return_value=("staff@neovatic.com", "staff", [TICKET])))
    reply = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="staff@neovatic.com", Bearer="test", session_id="summary",
        message="Summarize ticket ATG2612101 based on its recorded details.",
    )))
    assert reply.data is None
    assert "Ticket summary" in reply.response and "Joule icon missing" in reply.response
    assert "Priority: Medium" in reply.response and "Status: Created" in reply.response
    assert "No explicit resolution is recorded" in reply.response
    assert "Remarks: Investigation is pending" in reply.response
    model.assert_awaited_once()  # No second model call to invent a narrative.


@pytest.mark.parametrize("operation", ["list", "details", "summarize"])
def test_display_cap_does_not_reduce_detail_or_summary_followup_scope(operation):
    rows = [{**TICKET, "ticketNo": f"EVAL{2600000+i}", "status": "Created" if i < 1000 else "Closed"}
            for i in range(1100)]
    scopes = []
    reply = asyncio.run(read_only_planner.execute_analysis(
        {"steps": [{"operation": operation}]}, AsyncMock(), rows, "staff",
        email="scope@neovatic.com", session_id="presentation", on_result_scope=scopes.append,
    ))
    assert reply.count == 1100
    if operation == "summarize":
        assert reply.data is None
    else:
        assert len(reply.data) == 1000
    assert len(scopes[0]) == 1100
    assert len(ConversationStore().load("scope@neovatic.com", "presentation").ticket_ids) == 1100
    if operation != "summarize":
        assert "All matches remain available" in reply.response
    if operation == "summarize":
        assert "Closed: 100" in reply.response and "Created: 1000" in reply.response


def test_summary_from_workflow_preserves_enriched_evidence(monkeypatch):
    monkeypatch.setattr(read_only_planner, "_workflow", AsyncMock(return_value=[{
        "status": "Closed", "resolution": "Enabled the recorded Joule configuration", "rootCause": "Feature disabled",
    }]))
    reply = asyncio.run(read_only_planner.execute_analysis({"steps": [
        {"operation": "workflow", "ticket": TICKET["ticketNo"]},
        {"operation": "summarize", "source": 1},
    ]}, AsyncMock(), [TICKET], "staff"))
    assert "Recorded resolution: Enabled the recorded Joule configuration" in reply.response
    assert "Recorded root cause: Feature disabled" in reply.response
    assert reply.data is None
    assert "No explicit resolution is recorded" not in reply.response


def test_specific_field_question_keeps_its_answer_and_adds_full_record():
    assert requested_presentation("What is the priority of ATG2612101?") is None
    reply = asyncio.run(read_only_planner.execute_analysis({"steps": [
        {"operation": "records", "ticket": TICKET["ticketNo"], "field": "priority"},
    ]}, AsyncMock(), [TICKET], "staff"))
    assert "**priority**" in reply.response and "Medium" in reply.response
    assert reply.data[0]["customRecordedField"] == "Preserved evidence"


def test_empty_summary_does_not_invent_ticket_details():
    reply = asyncio.run(read_only_planner.execute_analysis(
        {"steps": [{"operation": "summarize", "ticket": TICKET["ticketNo"]}]}, AsyncMock(), [], "staff",
    ))
    assert reply.count == 0 and reply.data is None
    assert "No matching tickets" in reply.response


def test_summary_after_intermediate_list_does_not_render_detail_cards():
    reply = asyncio.run(read_only_planner.execute_analysis({"steps": [
        {"operation": "list", "ticket": TICKET["ticketNo"]},
        {"operation": "summarize", "source": 1},
    ]}, AsyncMock(), [TICKET], "staff"))
    assert reply.data is None and "Ticket summary" in reply.response


def test_explicit_summary_limit_remains_an_intentional_subset():
    rows = [{**TICKET, "ticketNo": f"EVAL{2600000+i}"} for i in range(10)]
    scopes = []
    reply = asyncio.run(read_only_planner.execute_analysis(
        {"steps": [{"operation": "summarize", "limit": 2}]}, AsyncMock(), rows, "staff", on_result_scope=scopes.append,
    ))
    assert reply.data is None and len(scopes[0]) == 2
    assert "2 matching tickets" in reply.response


def test_presentation_keeps_filters_requirements_and_evidence_operations():
    plan = {"requirements": ["Read workflow", "Summarize"], "steps": [
        {"operation": "workflow", "group": "SAP-AI", "priority": "High", "answers": [1]},
        {"operation": "list", "source": 1, "answers": [2]},
    ]}
    before = copy.deepcopy(plan)
    revised = enforce_presentation(plan, "summarize")
    assert plan == before
    assert revised["steps"][0] == before["steps"][0]
    assert revised["steps"][1] == {"operation": "summarize", "source": 1, "answers": [2]}
    read_only_planner.AnalysisPlan.model_validate(revised)


def test_creation_and_analytical_operations_are_not_rewritten():
    assert requested_presentation("Create a ticket with details about a missing icon") is None
    plan = {"steps": [{"operation": "assignments"}, {"operation": "count", "status": "Open"},
                      {"operation": "unavailable", "subject": "Consultant availability"}]}
    revised = enforce_presentation(plan, "summarize")
    assert revised["steps"][:3] == plan["steps"]
    assert revised["steps"][-1] == {"operation": "summarize", "source": 1}
    with pytest.raises(ValidationError):
        read_only_planner.Step(operation="details", field="priority")


def test_explicit_reference_prevents_unfiltered_summary_and_accepts_operation_alias():
    revised = enforce_presentation({"steps": [{"operation": "summary", "scope": "previous", "group": "SAP-AI"}]},
                                    "summarize", "Summarize ticket ATG2612101")
    assert revised["steps"] == [{"operation": "summarize", "scope": "available", "ticket": "ATG2612101"}]
    read_only_planner.AnalysisPlan.model_validate(revised)
    assert read_only_planner.Step(operation="details", ticket_no="ATG2612101").ticket == "ATG2612101"


def test_related_ticket_search_population_is_not_replaced_by_example_reference():
    plan = {"steps": [{"operation": "list", "group": "SAP-AI"}]}
    revised = enforce_presentation(plan, "details", "Show details of other tickets like ATG2612101")
    assert revised["steps"][0]["group"] == "SAP-AI"
    assert "ticket" not in revised["steps"][0]
