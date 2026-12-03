"""Prompt-size and execution-equivalence checks, independent of provider access."""
import asyncio
import copy
import json
import logging
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import query_engine
from models.schemas import ChatRequest
from services import chat_orchestrator, chat_service
from services.conversation_store import ConversationStore, ReadResult
from services.llm_context import compact_conversation_result, compact_json
from services.llm_usage import feature, record_usage


def test_large_scope_is_compact_without_mutation_or_missing_set_names():
    ids = [f"EVAL{2600000 + number}" for number in range(15515)]
    original = {
        "kind": "assignments", "ticket_ids": ids,
        "named_sets": {"November": ids, "October": ids[100:]},
        "filters": {"priority": "High|Very High"}, "missing": ["resolution"],
        "ambiguous": True, "topic": "Joule icon missing", "examined_count": 15515,
    }
    before = copy.deepcopy(original)
    compact = compact_conversation_result(original)
    assert original == before
    assert compact["ticket_count"] == 15515
    assert compact["named_set_counts"] == {"November": 15515, "October": 15415}
    assert set(compact["named_sets"]) == {"November", "October"}
    assert compact["filters"] == original["filters"]
    assert compact["ambiguous"] and compact["missing"] == ["resolution"]
    assert len(compact["ticket_ids"]) == 5
    assert len(compact_json(compact)) < len(json.dumps(original)) * 0.01


@pytest.mark.parametrize("size", [0, 1, 5, 49, 15515])
def test_scope_counts_are_exact_even_when_preview_is_short(size):
    ids = [f"EVAL{number}" for number in range(size)]
    result = compact_conversation_result({"ticket_ids": ids, "named_sets": {"set": ids}})
    assert result["ticket_count"] == size
    assert result["named_set_counts"]["set"] == size
    assert result["ticket_ids"] == ids[:5]


@pytest.mark.parametrize("question,step,expected", [
    ("How many of these tickets are closed?", {"operation": "count", "status": "Closed"}, 27),
    ("Among these, count High priority tickets still open.",
     {"operation": "count", "priority": "High", "status": "Open"}, 53),
    ("Within the November comparison set, count closed tickets.",
     {"operation": "count", "previous_set": "November", "status": "Closed"}, 25),
    ("For these tickets calculate closed percentages by client, excluding nothing from the denominator.",
     {"operation": "analyze", "analysis": {"actions": [
         {"type": "derive", "name": "is_closed", "expression": {"op": "eq", "args": [
             {"op": "field", "field": "status"}, {"op": "literal", "value": "Closed"}]}},
         {"type": "aggregate", "group_by": ["client"], "metrics": [
             {"name": "closed_count", "function": "count_if", "field": "is_closed"},
             {"name": "total", "function": "count"}]},
         {"type": "derive", "name": "closed_pct", "expression": {"op": "percentage", "args": [
             {"op": "field", "field": "closed_count"}, {"op": "field", "field": "total"}]}},
     ]}}, 80),
])
def test_compacted_prompt_executes_full_authorized_previous_scope(question, step, expected, monkeypatch):
    """Mocked plans test the transport/executor contract, not model understanding."""
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    email, session = "compact@neovatic.com", "full-scope"
    rows = [{"ticketNo": f"EVAL{2600000 + index}", "clientName": "Alpha", "priority": "High",
             "status": "Closed" if index % 3 == 0 else "Assigned"} for index in range(90)]
    ids = [row["ticketNo"] for row in rows]
    saved = ReadResult(ticket_ids=ids, named_sets={"November": ids[5:80]}, kind="assignments")
    ConversationStore().save(email, session, saved)
    # Access was revoked for the last ten tickets after the initial query.
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(return_value=(email, "staff", rows[:80])))
    step = {**step, "scope": "previous"}
    model = AsyncMock(return_value=compact_json({"action": "QUERY_TICKETS", "analysis_plan": {"steps": [step]}}))
    monkeypatch.setattr(chat_orchestrator, "_call_llm", model)
    response = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username=email, Bearer="test", session_id=session, message=question,
    )))
    assert response.success
    assert response.count == expected
    payload = json.loads(model.await_args.kwargs["prompt_text"])
    assert payload["conversation_result"]["ticket_count"] == 80
    assert payload["conversation_result"]["named_set_counts"]["November"] == 75
    assert len(payload["conversation_result"]["ticket_ids"]) == 5
    assert "previews only" in model.await_args.kwargs["system_instruction"]
    if response.analysis_result:
        measured = response.analysis_result[0]["rows"][0]
        assert measured["total"] == 80 and measured["closed_count"] == 27
        assert measured["closed_pct"] == 33.75
    state = ConversationStore().load(email, session)
    assert len(state.ticket_ids) == expected
    assert not set(state.ticket_ids) & set(ids[80:])


def test_explicit_ticket_outside_preview_remains_in_question(monkeypatch):
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    model = AsyncMock(return_value=compact_json({"action": "QUERY_TICKETS", "analysis_plan": {
        "steps": [{"operation": "list", "ticket": "EVAL2600999"}],
    }}))
    monkeypatch.setattr(chat_orchestrator, "_call_llm", model)
    asyncio.run(chat_orchestrator.run_chat_orchestrator("Show EVAL2600999", conversation_result={
        "ticket_ids": [f"EVAL{2600000+i}" for i in range(1000)], "named_sets": {},
    }))
    payload = json.loads(model.await_args.kwargs["prompt_text"])
    assert payload["user_message"] == "Show EVAL2600999"
    assert "EVAL2600999" not in payload["conversation_result"]["ticket_ids"]


def test_provider_usage_and_rejected_attempts_are_logged_without_content(monkeypatch, caplog):
    monkeypatch.setenv("NVIDIA_API_KEY", "secret-test-key")
    monkeypatch.setenv("MAIN_MODEL", "primary")
    monkeypatch.setenv("FALLBACK_MODELS", "backup")
    replies = iter(["invalid plan", '{"ok":true}'])

    async def post(*args, **kwargs):
        return SimpleNamespace(is_success=True, status_code=200, json=lambda: {
            "choices": [{"message": {"content": next(replies)}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 12, "total_tokens": 112,
                      "prompt_tokens_details": {"cached_tokens": 30},
                      "completion_tokens_details": {"reasoning_tokens": 4}, "cost": 0.001},
        })

    client = AsyncMock()
    client.__aenter__.return_value = client
    client.post.side_effect = post
    monkeypatch.setattr(query_engine.httpx, "AsyncClient", lambda **kwargs: client)
    with caplog.at_level(logging.INFO, logger="LLM_USAGE"):
        answer = asyncio.run(query_engine._call_llm(
            "private-ticket-content", system_instruction="secret-instructions", feature="complex_analysis",
            validate_response=lambda raw: raw == '{"ok":true}',
        ))
    assert answer == '{"ok":true}'
    logged = [json.loads(record.message) for record in caplog.records if record.name == "LLM_USAGE"]
    events = [event for event in logged if event["event"] == "llm_usage"]
    assert [event["accepted"] for event in logged if event["event"] == "llm_validation"] == [False, True]
    assert len({event["call_id"] for event in events}) == 1 and events[0]["call_id"]
    assert [event["model"] for event in events] == ["primary", "backup"]
    assert all(event["feature"] == "complex_analysis" for event in events)
    assert sum(event["total_tokens"] for event in events) == 224
    assert events[0]["cached_input_tokens"] == 30 and events[0]["reasoning_tokens"] == 4
    assert "private-ticket-content" not in caplog.text
    assert "secret-test-key" not in caplog.text and "secret-instructions" not in caplog.text


def test_unknown_usage_stays_unknown(caplog):
    with caplog.at_level(logging.INFO, logger="LLM_USAGE"):
        record_usage("model", "provider", "question", "instructions", None, 503, 10)
    event = json.loads(caplog.records[-1].message)
    assert event["total_tokens"] is None and event["input_tokens"] is None
    assert event["status"] == 503


def test_concurrent_features_do_not_mix(monkeypatch):
    seen = []

    async def provider(*args, **kwargs):
        await asyncio.sleep(0)
        seen.append(feature.get())
        return "ok"

    monkeypatch.setattr(query_engine, "_call_model_by_name", provider)

    async def run():
        await asyncio.gather(query_engine._call_llm("a", feature="draft"),
                             query_engine._call_llm("b", feature="analysis"))
        assert feature.get() == "unspecified"

    asyncio.run(run())
    assert sorted(seen) == ["analysis", "draft"]


@pytest.mark.parametrize("budget,json_response,expected", [(1200, False, 1200), (None, False, 1024), (None, True, 512)])
def test_gemini_receives_output_budget_and_reports_usage(budget, json_response, expected, monkeypatch, caplog):
    genai = ModuleType("google.genai")
    types = ModuleType("google.genai.types")
    types.GenerateContentConfig = lambda **kwargs: kwargs
    genai.types = types
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", types)
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    generate = AsyncMock(return_value=SimpleNamespace(text="ok", usage_metadata=SimpleNamespace(model_dump=lambda: {
        "prompt_token_count": 100, "candidates_token_count": 10, "total_token_count": 115, "thoughts_token_count": 5,
    })))
    monkeypatch.setattr(query_engine, "GENAI_CLIENT", SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate))))
    with caplog.at_level(logging.INFO, logger="LLM_USAGE"):
        assert asyncio.run(query_engine._call_gemini("private", max_tokens=budget, json_response=json_response)) == "ok"
    assert generate.await_args.kwargs["config"]["max_output_tokens"] == expected
    event = json.loads(caplog.records[-1].message)
    assert event["total_tokens"] == 115 and event["reasoning_tokens"] == 5
