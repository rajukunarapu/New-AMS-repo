import asyncio
from unittest.mock import AsyncMock, patch
from services.ticket_index_metadata import reconcile_records, ticket_metadata
from services.similar_ticket_service import _vector_documents
from services.ticket_evidence_answer import answer_ticket_evidence


def test_reassignment_updates_metadata_and_description_changes_reembed():
    row = {"ticketNo": "AMS9001", "description": "Joule icon missing", "status": "Open"}
    key, (_, text) = next(iter(_vector_documents([row]).items()))
    original = ticket_metadata(row, [{"ticketId": key, "name": "Priya", "assigintoindividual": 7}], text)
    store = AsyncMock()
    store.model = "nemotron"
    store.fetch_metadata.return_value = {key: {**original, "embedding_model": store.model}}
    changed = {**row, "status": "Closed"}
    asyncio.run(reconcile_records(store, [changed], [{"ticketId": key, "name": "Nikhil", "assigintoindividual": 8}]))
    store.upsert.assert_not_awaited()
    updated = store.update_metadata.await_args.args[1]
    assert updated["consultant_name"] == "Nikhil" and updated["status"] == "closed"
    assert updated["text_hash"] == original["text_hash"]
    asyncio.run(reconcile_records(store, [{**changed, "description": "Joule cannot start"}], []))
    assert list(store.upsert.await_args.args[0]) == [key]
    assert store.upsert.await_args.kwargs["metadata"][key]["consultant_name"] == ""


def test_llm_facts_must_match_the_actual_ticket_fields():
    rows = [{"ticketNo": "AMS9001", "description": "Joule icon missing", "status": "Open"}]
    with patch("services.ticket_evidence_answer._call_llm", new=AsyncMock(return_value='{"facts":[{"ticket_id":"AMS9001","field":"status","value":"closed"}]}')):
        assert asyncio.run(answer_ticket_evidence("Status?", rows, [])) is None
    with patch("services.ticket_evidence_answer._call_llm", new=AsyncMock(return_value='{"facts":[{"ticket_id":"AMS9001","field":"status","value":"open"}]}')):
        assert "open" in asyncio.run(answer_ticket_evidence("Status?", rows, []))



def test_llm_can_summarize_grounded_facts_but_rejects_invented_counts():
    rows = [{"ticketNo": "AMS9001", "description": "Joule icon missing", "status": "Open"}]
    valid = '{"facts":[{"ticket_id":"AMS9001","field":"description","value":"Joule icon missing"}],"answer":"The recorded case concerns a missing Joule icon [AMS9001]."}'
    with patch("services.ticket_evidence_answer._call_llm", new=AsyncMock(return_value=valid)):
        answer = asyncio.run(answer_ticket_evidence("What happened?", rows, []))
        assert answer.startswith("The recorded case")
    invalid = valid.replace("The recorded case concerns", "There are 99 tickets concerning")
    with patch("services.ticket_evidence_answer._call_llm", new=AsyncMock(return_value=invalid)):
        answer = asyncio.run(answer_ticket_evidence("What happened?", rows, []))
        assert "99" not in answer
