import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from models.schemas import ChatRequest
from services.conversation_store import ConversationStore, ReadResult
from services import chat_orchestrator, chat_service
from services.read_only_planner import AnalysisPlan, execute_analysis


def test_result_survives_store_recreation_and_is_account_scoped(conversation_database):
    first = ConversationStore(conversation_database)
    first.save("a@neovatic.com", "shared", ReadResult(
        kind="assignments", ticket_ids=["ONE"], named_sets={"November": ["ONE"]},
    ))
    recreated = ConversationStore(conversation_database)
    assert recreated.load("A@neovatic.com", "shared").named_sets == {"November": ["ONE"]}
    assert recreated.load("b@neovatic.com", "shared") is None
    assert recreated.load("a@neovatic.com", "other") is None


def test_incomplete_requirement_plan_is_rejected():
    with pytest.raises(ValidationError):
        AnalysisPlan.model_validate({
            "requirements": ["Rank workload", "Verify availability"],
            "steps": [{"operation": "assignments", "answers": [1]}],
        })


def test_assignment_refinement_uses_common_state_and_rechecks_visibility(monkeypatch):
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    rows = [
        {"ticketNo": "TEST260001", "priority": "High", "status": "Assigned", "assignee": "Alex"},
        {"ticketNo": "TEST260002", "priority": "Low", "status": "Assigned", "assignee": "Alex"},
        {"ticketNo": "TEST260003", "priority": "High", "status": "Closed", "assignee": "Sam"},
    ]
    scope = AsyncMock(return_value=("test@neovatic.com", "staff", rows))
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", scope)
    decisions = [
        {"action": "QUERY_TICKETS", "analysis_plan": {
            "requirements": ["Rank consultant assignments"], "steps": [
                {"operation": "assignments", "answers": [1]},
            ],
        }},
        {"action": "QUERY_TICKETS", "analysis_plan": {
            "requirements": ["Rank High priority assignments among previous results"], "steps": [
                {"operation": "assignments", "scope": "previous", "priority": "High", "answers": [1]},
            ],
        }},
        {"action": "QUERY_TICKETS", "analysis_plan": {"steps": [
            {"operation": "count", "scope": "previous"},
        ]}},
    ]
    model = AsyncMock(side_effect=[json.dumps(decision) for decision in decisions])
    monkeypatch.setattr(chat_orchestrator, "_call_llm", model)

    async def run():
        async def ask(message):
            return await chat_service.ChatService.process_chat(ChatRequest(
                username="test@neovatic.com", Bearer="test", session_id="ranking", message=message,
            ))
        first = await ask("Who got assigned to the most tickets?")
        assert "Alex" in first.response and first.count == 3
        second = await ask("Among these who got high priority tickets assigned?")
        assert "Alex" in second.response and "Sam" in second.response
        assert second.count == 2
        saved = ConversationStore().load("test@neovatic.com", "ranking")
        assert set(saved.ticket_ids) == {"TEST260001", "TEST260003"}
        scope.return_value = ("test@neovatic.com", "staff", rows[:1])
        third = await ask("How many of these remain accessible?")
        assert third.count == 1
        payload = json.loads(model.await_args_list[1].kwargs["prompt_text"])
        assert payload["conversation_result"]["kind"] == "assignments"

    asyncio.run(run())


def test_named_comparison_set_can_be_selected_after_restart(monkeypatch):
    email = "test@neovatic.com"
    ConversationStore().save(email, "comparison", ReadResult(
        ambiguous=True, named_sets={"November tickets": ["ONE"], "October tickets": ["TWO"]},
    ))
    reply = asyncio.run(execute_analysis(
        {"steps": [{"operation": "count", "scope": "previous", "previous_set": "November tickets"}]},
        AsyncMock(), [{"ticketNo": "ONE"}, {"ticketNo": "TWO"}, {"ticketNo": "OTHER"}],
        "staff", email=email, session_id="comparison",
    ))
    assert "1 matching tickets" in reply.response


def test_draft_session_names_include_account():
    from services.ticket_creator_service import TicketSessionManager

    assert TicketSessionManager.get_session_key("a@example.com", "shared") != (
        TicketSessionManager.get_session_key("b@example.com", "shared")
    )


def test_draft_survives_manager_recreation():
    from services.ticket_creator_service import TicketSessionManager

    key = TicketSessionManager.get_session_key("a@example.com", "draft")
    TicketSessionManager.set_draft(key, {"descriptionofTicket": "Login fails", "priority": "High"})
    assert ConversationStore().load_draft(key)["priority"] == "High"
    recovered = TicketSessionManager.get_draft(key)
    assert recovered["descriptionofTicket"] == "Login fails"
    TicketSessionManager.clear_draft(key)
    assert TicketSessionManager.get_draft(key) is None


def test_expired_result_cannot_be_reused(conversation_database):
    import sqlite3
    from contextlib import closing

    store = ConversationStore()
    store.save("a@example.com", "session", ReadResult(ticket_ids=["ONE"]))
    with closing(sqlite3.connect(conversation_database)) as connection:
        connection.execute("UPDATE read_results SET expires=0")
        connection.commit()
    assert store.load("a@example.com", "session") is None


def test_planned_list_preserves_table_records_and_returned_scope():
    rows = [{"ticketNo": "ONE", "clientName": "ATG", "priority": "High"},
            {"ticketNo": "TWO", "clientName": "ATG", "priority": "Low"}]
    scopes = []
    reply = asyncio.run(execute_analysis(
        {"steps": [{"operation": "list", "limit": 1}]}, AsyncMock(), rows, "staff",
        on_result_scope=scopes.append,
    ))
    assert reply.count == 2
    assert len(reply.data) == 1
    assert reply.data[0]["clientName"] == "ATG"
    assert len(scopes[0]) == 1


def test_shared_lease_blocks_other_worker_and_checks_owner():
    first, second = ConversationStore(), ConversationStore()
    assert first.claim("same-conversation", "worker-one")
    assert not second.claim("same-conversation", "worker-two")
    second.release("same-conversation", "wrong-owner")
    assert not second.claim("same-conversation", "worker-two")
    first.release("same-conversation", "worker-one")
    assert second.claim("same-conversation", "worker-two")
    second.release("same-conversation", "worker-two")


def test_completed_submission_replays_without_resubmitting(monkeypatch):
    from routers import chat
    from models.schemas import ChatResponse

    submit = AsyncMock(return_value=ChatResponse(
        success=True, response="Created", action_type="ticket_created", data=[{"ticketNo": "ONE"}], count=1,
    ))
    monkeypatch.setattr(chat.ChatService, "process_chat", submit)

    async def run():
        request = ChatRequest(username="a@example.com", Bearer="test", session_id="confirmation", message="Submit")
        first = await chat.chat_endpoint(request)
        second = await chat.chat_endpoint(request)
        assert first.data == second.data
        assert first.request_id == second.request_id
        assert submit.await_count == 1

    asyncio.run(run())


def test_same_conversation_requests_execute_serially(monkeypatch):
    from routers import chat
    from models.schemas import ChatResponse

    active = 0

    async def service(request):
        nonlocal active
        active += 1
        assert active == 1
        await asyncio.sleep(0.02)
        active -= 1
        return ChatResponse(success=True, response="Done", action_type="query", count=1)

    monkeypatch.setattr(chat.ChatService, "process_chat", service)

    async def run():
        request = ChatRequest(username="a@example.com", Bearer="test", session_id="serial", message="Count")
        first, second = await asyncio.gather(chat.chat_endpoint(request), chat.chat_endpoint(request))
        assert first.count == second.count == 1

    asyncio.run(run())


def test_assignee_field_uses_verified_assignment_details_for_entire_scope():
    rows = [{"ticketNo": f"TEST26000{index}"} for index in range(1, 7)]
    ams = AsyncMock()
    ams.get_ticket_details.return_value = [
        {"ticketNo": row["ticketNo"], "consultantName": "Alex"} for row in rows
    ]
    result = asyncio.run(execute_analysis(
        {"steps": [{"operation": "records", "field": "assignee"}]}, ams, rows, "staff",
    ))
    assert "Alex" in result.response
    assert "6 tickets" in result.response
    assert result.count == 6
    assert len(result.data) == 6


def test_recent_problem_can_search_older_closed_cases(monkeypatch):
    from services import read_only_planner

    monkeypatch.setenv("AMS_SIMILAR_TICKETS_ENABLED", "true")
    current = {"ticketNo": "CURRENT", "status": "Open", "module": "SAP-MM",
               "description": "Purchase order approval times out", "reportedon": "2026-11-20"}
    old = {"ticketNo": "OLD", "status": "Closed", "module": "SAP-MM",
           "description": "Purchase order approval times out", "reportedon": "2026-01-01"}
    rank = AsyncMock(return_value=[old])
    monkeypatch.setattr(read_only_planner, "_rank_available", rank)
    monkeypatch.setattr(read_only_planner, "_workflow", AsyncMock(return_value=[
        {"status": "Closed", "resolutionNotes": "Repaired approval configuration"}
    ]))
    response = asyncio.run(execute_analysis({"steps": [
        {"operation": "list", "group_or_module": "SAP-MM", "start": "2026-11-01", "end": "2026-11-30"},
        {"operation": "similar", "topic_from": 1, "status": "Closed"},
        {"operation": "workflow", "source": 2},
    ]}, AsyncMock(), [current, old], "staff"))
    assert rank.await_args.args[0] == "Purchase order approval times out"
    assert rank.await_args.args[1] == [old]
    assert "Repaired approval configuration" in response.response
