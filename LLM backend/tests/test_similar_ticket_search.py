import asyncio
import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from services.similar_ticket_service import (
    _semantic_rank,
    _vector_documents,
    is_broad_similarity_request,
    similar_ticket_topic,
)
from services.similar_ticket_vectors import SimilarTicketVectors


def test_joule_related_ticket_request_uses_similarity():
    message = "Show me all tickets related to Joule"
    assert similar_ticket_topic(message) == "Joule"
    assert is_broad_similarity_request(message)
    assert similar_ticket_topic("How many open SAP-AI tickets?") is None


def test_semantic_ranking_hydrates_ams_rows_without_literal_overlap():
    rows = [
        {"ticketNo": "AI00001", "description": "The assistant hangs during sign-in"},
        {"ticketNo": "AI00002", "description": "Stock transfer discrepancy"},
    ]
    keys = list(_vector_documents(rows))
    search = AsyncMock(return_value=[keys[0], "outside-scope"])
    from services.ticket_index_metadata import problem_hash
    metadata = {key: {"text_hash": problem_hash(text)} for key, (_, text) in _vector_documents(rows).items()}
    with patch.object(SimilarTicketVectors, "fetch_metadata", new=AsyncMock(return_value=metadata)), patch.object(SimilarTicketVectors, "__init__", return_value=None), patch.object(
        SimilarTicketVectors, "search", search
    ):
        assert asyncio.run(_semantic_rank("Joule", rows, 5)) == [rows[0]]
    assert search.await_args.args[1][:2] == keys


@pytest.mark.parametrize(("model", "host", "dimension"), [
    ("text-embedding-3-small", "api.openai.com", 2),
    ("nvidia/nemotron-3.5-embed-1b", "integrate.api.nvidia.com", 1024),
])
def test_pinecone_scopes_results_and_backfills_the_same_record_keys(monkeypatch, model, host, dimension):
    for name, value in {
        "PINECONE_INDEX_HOST": "pilot.svc.pinecone.io",
        "PINECONE_NAMESPACE": "ams-pilot",
        "PINECONE_API_KEY": "test-pinecone",
        "EMBEDDING_API_KEY": "test-embedding",
        "EMBEDDING_MODEL": model,
        "EMBEDDING_DIM": str(dimension),
        "AMS_SIMILAR_TICKETS_MIN_SCORE": "0.35",
    }.items():
        monkeypatch.setenv(name, value)

    vector = [0.1] * dimension
    embedding_modes = []

    def reply(request):
        body = json.loads(request.content)
        if request.url.path == "/v1/embeddings":
            assert request.url.host == host
            assert body["model"] == model
            assert body["dimensions"] == dimension
            if model.startswith("nvidia/"):
                assert body["modality"] == "text"
                embedding_modes.append(body["input_type"])
            else:
                assert "input_type" not in body
            return httpx.Response(200, json={"data": [{"index": 0, "embedding": vector}]})
        assert body["namespace"] == "ams-pilot"
        if request.url.path == "/vectors/upsert":
            assert body["vectors"] == [
                {
                    "id": "allowed", "values": vector,
                    "metadata": {"record_key": "allowed", "embedding_model": model},
                }
            ]
            return httpx.Response(200, json={"upsertedCount": 1})
        assert request.url.path == "/query"
        assert body["filter"] == {
            "record_key": {"$in": ["allowed", "low-score"]},
            "embedding_model": {"$eq": model},
        }
        return httpx.Response(200, json={"matches": [
            {"id": "outside-scope", "score": 0.98},
            {"id": "allowed", "score": 0.85},
            {"id": "low-score", "score": 0.1},
        ]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            store = SimilarTicketVectors(client)
            assert await store.upsert({"allowed": "An approved description"}) == 1
            assert await store.search("Joule", ["allowed", "low-score"], 5) == ["allowed"]

    asyncio.run(run())

    if model.startswith("nvidia/"):
        assert embedding_modes == ["passage", "query"]
