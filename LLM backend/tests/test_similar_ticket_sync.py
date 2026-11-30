import asyncio
from unittest.mock import AsyncMock, patch

from services.similar_ticket_service import _vector_documents
from services.similar_ticket_sync import _sync


def test_sync_filters_approved_rows_and_updates_metadata_without_reembedding(monkeypatch):
    for name, value in {
        "AMS_RAG_SYNC_EMAIL": "sync@example.test",
        "AMS_RAG_SYNC_PASSWORD": "test",
        "AMS_RAG_SYNC_APPROVED_TICKETS": "AMS9001,AMS9002",
        "AMS_RAG_SYNC_APPROVED_CLIENTS": "",
        "AMS_RAG_SYNC_APPROVED_SOLUTIONS": "false",
    }.items():
        monkeypatch.setenv(name, value)

    rows = [
        {"ticketNo": "AMS9001", "description": "Joule sign-in issue", "status": "Closed"},
        {"ticketNo": "AMS9002", "description": "Joule timeout in test", "status": "Open"},
        {"ticketNo": "AMS9003", "description": "This ticket is outside the approved scope"},
    ]
    first, second = list(_vector_documents(rows))[:2]
    ams = AsyncMock()
    ams.get_tickets.return_value = rows
    ams.get_ticket_details.return_value = [{"ticketId": "AMS9001", "priority": "Medium"}]
    vector_store = AsyncMock()
    vector_store.model = "embedding-model"
    vector_store.fetch_metadata.return_value = {
        first: {"embedding_model": "embedding-model", "status": "Open",
                "text_hash": __import__("hashlib").sha256(b"Joule sign-in issue").hexdigest()}
    }
    with patch("services.similar_ticket_sync.AMSApi", return_value=ams), patch(
        "services.similar_ticket_sync.SimilarTicketVectors", return_value=vector_store
    ):
        asyncio.run(_sync())

    vector_store.fetch_metadata.assert_awaited_once_with([first, second])
    vector_store.upsert.assert_awaited_once()
    assert list(vector_store.upsert.await_args.args[0]) == [second]
    values = vector_store.update_metadata.await_args.args[1]
    assert values["status"] == "closed"
    assert values["ticket_no"] == first
    assert values["description"] == "Joule sign-in issue"
