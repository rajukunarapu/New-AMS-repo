import asyncio
from unittest.mock import AsyncMock, patch

from query_engine import normalize_ticket_record
from services.read_only_planner import execute_analysis
from services.similar_ticket_service import _assignee, _vector_documents, load_assignment_details
from services.similar_ticket_sync import _sync
from services.ticket_index_metadata import reconcile_records, ticket_metadata


def test_ticket_name_is_current_assignment_and_blank_is_authoritative():
    stale = [{"ticketNo": "TEST9001", "name": "Previous Consultant", "assigintoindividual": 1}]
    assert _assignee({"ticketNo": "TEST9001", "name": "Current Consultant"}, stale)[0] == "Current Consultant"
    assert _assignee({"ticketNo": "TEST9001", "name": ""}, stale) == (None, "Unassigned in AMS")
    assert _assignee({"ticketNo": "TEST9001"}, stale)[0] == "Previous Consultant"


def test_normalization_maps_assignment_and_type_without_using_name_as_description():
    ticket = normalize_ticket_record({
        "ticketNo": "TEST9001", "name": "Current Consultant", "description": "",
        "typeofTicket": "Change Request",
    })
    assert ticket["assignee"] == "Current Consultant"
    assert ticket["description"] == ""
    assert ticket["typeofticket"] == "Change Request"
    assert _vector_documents([{"ticketNo": "TEST9001", "name": "Current Consultant"}]) == {}


def test_supplemental_assignment_lookup_is_only_for_legacy_records():
    ams = AsyncMock()
    ams.get_ticket_details.return_value = [{"ticketNo": "LEGACY", "name": "Legacy Consultant"}]

    async def run():
        assert await load_assignment_details(ams, [
            {"ticketNo": "ONE", "name": "Current Consultant"}, {"ticketNo": "TWO", "name": ""},
        ]) == []
        ams.get_ticket_details.assert_not_awaited()
        result = await load_assignment_details(ams, [{"ticketNo": "LEGACY"}])
        assert result[0]["name"] == "Legacy Consultant"
        ams.get_ticket_details.assert_awaited_once_with(timeout=8)

    asyncio.run(run())


def test_planned_rankings_use_ticket_api_assignment_without_details():
    rows = [
        {"ticketNo": "ONE", "name": "Alex", "priority": "High", "description": "Login failure"},
        {"ticketNo": "TWO", "name": "Alex", "priority": "Low", "description": "Posting failure"},
        {"ticketNo": "THREE", "name": "", "priority": "High", "description": "Timeout"},
    ]
    ams = AsyncMock()
    reply = asyncio.run(execute_analysis(
        {"steps": [{"operation": "assignments", "priority": "High"}]}, ams, rows, "staff",
    ))
    assert "Alex" in reply.response
    assert reply.count == 2
    assert "THREE" in reply.response
    ams.get_ticket_details.assert_not_awaited()


def test_assignment_change_updates_metadata_without_reembedding():
    original = {"ticketNo": "TEST9001", "name": "Alex", "description": "Login failure",
                "typeofTicket": "Incident"}
    key, (_, text) = next(iter(_vector_documents([original]).items()))
    old = ticket_metadata(original, [], text)
    store = AsyncMock()
    store.model = "embedding-model"
    store.fetch_metadata.return_value = {key: {**old, "embedding_model": store.model}}
    changed = {**original, "name": "Sam"}
    asyncio.run(reconcile_records(store, [changed], []))
    store.upsert.assert_not_awaited()
    metadata = store.update_metadata.await_args.args[1]
    assert metadata["consultant_name"] == "Sam"
    assert metadata["ticket_type"] == "Incident"
    assert metadata["assignment_source"] == "AMS Ticket API"
    stale = [{"ticketNo": "TEST9001", "name": "Alex", "assigintoindividual": 7}]
    assert ticket_metadata(changed, stale, text)["consultant_id"] == ""


def test_sync_uses_ticket_api_only_for_current_records(monkeypatch):
    monkeypatch.setenv("AMS_RAG_SYNC_EMAIL", "sync@example.test")
    monkeypatch.setenv("AMS_RAG_SYNC_PASSWORD", "test")
    monkeypatch.setenv("AMS_RAG_SYNC_APPROVED_TICKETS", "TEST9001")
    monkeypatch.setenv("AMS_RAG_SYNC_APPROVED_CLIENTS", "")
    ams = AsyncMock()
    ams.get_tickets.return_value = [
        {"ticketNo": "TEST9001", "name": "Alex", "description": "Login failure"},
        {"ticketNo": "OUTSIDE", "description": "Legacy record outside approved scope"},
    ]
    with patch("services.similar_ticket_sync.AMSApi", return_value=ams), patch(
        "services.ticket_index_metadata.reconcile_records", new=AsyncMock(return_value=1),
    ) as reconcile, patch("services.similar_ticket_sync.SimilarTicketVectors"):
        asyncio.run(_sync())
    ams.get_tickets.assert_awaited_once()
    ams.get_ticket_details.assert_not_awaited()
    assert reconcile.await_args.args[1] == [ams.get_tickets.return_value[0]]


def test_legacy_single_ticket_assignment_fallback_uses_consultant_not_group(monkeypatch):
    from services import chat_orchestrator

    monkeypatch.setattr(chat_orchestrator, "_call_llm", AsyncMock(return_value=None))
    reply = asyncio.run(chat_orchestrator.generate_dynamic_query_narrative(
        "Who is assigned to TEST9001?", {"aggregation": "detail"}, 1, {},
        [{"ticketNo": "TEST9001", "name": "Alex", "module": "SAP-AI", "status": "Assigned"}],
    ))
    assert "Alex" in reply
    assert "assigned to **SAP-AI**" not in reply
