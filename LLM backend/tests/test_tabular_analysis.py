import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from models.schemas import ChatRequest
from services import chat_orchestrator, chat_service, read_only_planner
from services.tabular_analysis import AnalysisSpec, run_analysis

FIELD = lambda name: {"op": "field", "field": name}
LITERAL = lambda value: {"op": "literal", "value": value}


def elapsed(end="closed_at", start="created_at", unit="days"):
    return {"type": "derive", "name": "elapsed", "expression": {
        "op": "date_diff", "unit": unit, "args": [FIELD(end), FIELD(start)],
    }}


def test_ticket_duration_and_missing_dates():
    rows = [
        {"ticketNo": "ONE", "createddate": "2026-11-01T06:00:00Z", "closedondate": "2026-11-04T12:00:00Z"},
        {"ticketNo": "TWO", "createddate": "2026-11-01"},
        {"ticketNo": "THREE", "createddate": "2026-11-04", "closedondate": "2026-11-01"},
    ]
    result = run_analysis({"actions": [elapsed(), {"type": "select", "fields": ["ticket_id", "elapsed"]}]}, rows)
    assert result["rows"] == [
        {"ticket_id": "ONE", "elapsed": 3.25},
        {"ticket_id": "TWO", "elapsed": None},
        {"ticket_id": "THREE", "elapsed": None},
    ]
    assert result["coverage"][0]["missing"] == 2


def test_percentage_preserves_population_denominator_and_zero_is_unknown():
    spec = {"actions": [
        {"type": "derive", "name": "closed_marker", "expression": {
            "op": "if", "args": [{"op": "eq", "args": [FIELD("status"), LITERAL("closed")]}, LITERAL(1), LITERAL(0)],
        }},
        {"type": "aggregate", "metrics": [
            {"name": "closed_count", "function": "sum", "field": "closed_marker"},
            {"name": "total", "function": "count"},
        ]},
        {"type": "derive", "name": "percentage", "expression": {
            "op": "multiply", "args": [LITERAL(100), {"op": "divide", "args": [FIELD("closed_count"), FIELD("total")]}],
        }},
    ]}
    result = run_analysis(spec, [{"ticketNo": "ONE", "status": "Closed"},
                                 {"ticketNo": "TWO", "status": "Assigned"}])
    assert result["rows"][0]["percentage"] == 50
    assert run_analysis(spec, [])["rows"][0]["percentage"] is None


def test_fastest_resolver_uses_explicit_evidence_and_sample_counts():
    rows = [
        {"ticketNo": "ONE", "name": "Current Assignee", "resolvedByName": "Resolver A",
         "createddate": "2026-11-01", "resolvedon": "2026-11-03"},
        {"ticketNo": "TWO", "name": "Current Assignee", "resolvedByName": "Resolver A",
         "createddate": "2026-11-01", "resolvedon": "2026-11-05"},
        {"ticketNo": "THREE", "name": "Other Assignee", "resolvedByName": "Resolver B",
         "createddate": "2026-11-01", "resolvedon": "2026-11-02"},
    ]
    result = run_analysis({"actions": [
        elapsed("resolved_at"),
        {"type": "aggregate", "group_by": ["resolved_by"], "metrics": [
            {"name": "mean_days", "function": "mean", "field": "elapsed"},
            {"name": "measured", "function": "count", "field": "elapsed"},
        ]},
        {"type": "sort", "fields": ["mean_days"], "direction": "asc"},
        {"type": "limit", "count": 1},
    ]}, rows)
    assert result["rows"][0] == {"resolved_by": "Resolver B", "mean_days": 1, "measured": 1}
    assert result["ticket_ids"] == ["THREE"]


def test_age_uses_one_execution_clock_and_monthly_grouping():
    rows = [{"ticketNo": "ONE", "createddate": "2026-11-30T00:00:00Z"},
            {"ticketNo": "TWO", "createddate": "2026-12-01T00:00:00Z"}]
    result = run_analysis({"actions": [
        {"type": "derive", "name": "age_hours", "expression": {
            "op": "date_diff", "unit": "hours", "args": [{"op": "now"}, FIELD("created_at")],
        }},
        {"type": "derive", "name": "month", "expression": {"op": "date_part", "args": [FIELD("created_at")]}},
        {"type": "aggregate", "group_by": ["month"], "metrics": [
            {"name": "mean_age_hours", "function": "mean", "field": "age_hours"},
        ]},
    ]}, rows, now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert result["rows"] == [{"month": "2026-11", "mean_age_hours": 72},
                              {"month": "2026-12", "mean_age_hours": 48}]


@pytest.mark.parametrize("actions", [
    [{"type": "derive", "name": "anything", "expression": FIELD("__import__")}],
    [{"type": "derive", "name": "status", "expression": LITERAL("Closed")}],
    [{"type": "sort", "fields": ["invented_field"]}],
    [{"type": "derive", "name": "anything", "expression": {"op": "exec", "value": "bad"}}],
])
def test_unavailable_columns_and_code_are_rejected(actions):
    with pytest.raises(ValidationError):
        AnalysisSpec.model_validate({"actions": actions})


def test_generic_customer_analysis_cannot_expose_consultants():
    response = asyncio.run(read_only_planner.execute_analysis({"steps": [{
        "operation": "analyze", "analysis": {"actions": [
            {"type": "select", "fields": ["assignee"]},
        ]},
    }]}, AsyncMock(), [{"ticketNo": "ONE", "name": "Private"}], "customer"))
    assert "restricted" in response.response
    assert response.analysis_result is None


def test_workflow_enriches_recorded_resolver_for_following_analysis(monkeypatch):
    monkeypatch.setattr(read_only_planner, "_workflow", AsyncMock(return_value=[{
        "status": "Closed", "resolvedByName": "Confirmed Resolver",
        "resolvedDate": "2026-11-03", "resolutionNotes": "Recorded fix",
    }]))
    reply = asyncio.run(read_only_planner.execute_analysis({"steps": [
        {"operation": "workflow"},
        {"operation": "analyze", "source": 1, "analysis": {"actions": [
            elapsed("resolved_at"), {"type": "select", "fields": ["ticket_id", "resolved_by", "elapsed"]},
        ]}},
    ]}, AsyncMock(), [{"ticketNo": "ONE", "name": "Assignee", "createddate": "2026-11-01"}], "staff"))
    assert reply.analysis_result[0]["rows"] == [{"ticket_id": "ONE", "resolved_by": "Confirmed Resolver", "elapsed": 2}]


def test_actual_chat_entry_executes_generic_model_plan(monkeypatch):
    import json

    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(return_value=(
        "test@neovatic.com", "staff", [
            {"ticketNo": "ONE", "createddate": "2026-11-01", "closedondate": "2026-11-05"},
        ],
    )))
    monkeypatch.setattr(chat_orchestrator, "_call_llm", AsyncMock(return_value=json.dumps({
        "action": "QUERY_TICKETS", "analysis_plan": {
            "requirements": ["Elapsed duration"], "steps": [{
                "operation": "analyze", "ticket": "ONE", "answers": [1],
                "analysis": {"actions": [elapsed(), {"type": "select", "fields": ["ticket_id", "elapsed"]}]},
            }],
        },
    })))
    reply = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="test@neovatic.com", Bearer="test", message="How many days did ONE last?",
    )))
    assert reply.analysis_result[0]["rows"][0]["elapsed"] == 4
    assert "calendar time" in reply.response


def test_workload_share_uses_computed_global_denominator():
    result = run_analysis({"actions": [
        {"type": "aggregate", "group_by": ["assignee"], "metrics": [
            {"name": "assigned", "function": "count"},
        ]},
        {"type": "window", "metrics": [{"name": "total", "function": "sum", "field": "assigned"}]},
        {"type": "derive", "name": "share", "expression": {
            "op": "multiply", "args": [LITERAL(100), {"op": "divide", "args": [FIELD("assigned"), FIELD("total")]}],
        }},
        {"type": "select", "fields": ["assignee", "assigned", "share"]},
    ]}, [{"ticketNo": "ONE", "name": "Alex"}, {"ticketNo": "TWO", "name": "Alex"},
         {"ticketNo": "THREE", "name": "Sam"}])
    assert result["rows"] == [{"assignee": "Alex", "assigned": 2, "share": 66.6667},
                              {"assignee": "Sam", "assigned": 1, "share": 33.3333}]


def test_missing_resolution_evidence_triggers_one_bounded_replan(monkeypatch):
    initial = {"steps": [{
        "operation": "analyze", "analysis": {"actions": [
            elapsed("resolved_at"), {"type": "select", "fields": ["resolved_by", "elapsed"]},
        ]},
    }]}
    repaired = {"steps": [
        {"operation": "workflow"},
        {"operation": "analyze", "source": 1, "analysis": {"actions": [
            elapsed("resolved_at"), {"type": "select", "fields": ["resolved_by", "elapsed"]},
        ]}},
    ]}
    planner = AsyncMock(return_value={"action": "QUERY_TICKETS", "analysis_plan": repaired})
    monkeypatch.setattr(chat_orchestrator, "run_chat_orchestrator", planner)
    monkeypatch.setattr(read_only_planner, "_workflow", AsyncMock(return_value=[{
        "status": "Closed", "resolvedByName": "Verified Resolver", "resolvedDate": "2026-11-03",
    }]))
    reply = asyncio.run(chat_service._run_read_analysis(
        initial, AsyncMock(), [{"ticketNo": "ONE", "createddate": "2026-11-01", "name": "Assignee"}],
        "staff", "on", "test@neovatic.com", "repair", question="Who resolved this and how long did it take?",
    ))
    assert reply.analysis_result[0]["rows"] == [{"resolved_by": "Verified Resolver", "elapsed": 2}]
    planner.assert_awaited_once()
    assert "resolved_at" in planner.await_args.kwargs["resource_observations"]["missing_requested_fields"]


def test_flat_pipeline_and_api_field_aliases_compile_to_same_analysis():
    plan = read_only_planner.AnalysisPlan.model_validate({
        "requirements": ["Mean lifetime by client"],
        "steps": [
            {"operation": "derive", "name": "elapsedDays", "expression": {
                "op": "date_diff", "args": [FIELD("closedondate"), FIELD("createddate")],
            }},
            {"operation": "aggregate", "group_by": ["clientName"], "metrics": [
                {"name": "meanDays", "function": "mean", "field": "elapsedDays"},
            ]},
        ],
    })
    assert len(plan.steps) == 1
    result = run_analysis(plan.steps[0].analysis, [
        {"ticketNo": "ONE", "clientName": "Alpha", "createddate": "2026-11-01", "closedondate": "2026-11-03"},
    ])
    assert result["rows"] == [{"client": "Alpha", "mean_days": 2}]


def test_conditional_count_and_percentage_are_general_operations():
    result = run_analysis({"actions": [
        {"type": "derive", "name": "closed", "expression": {"op": "eq", "args": [FIELD("status"), LITERAL("closed")]}},
        {"type": "aggregate", "metrics": [
            {"name": "numerator", "function": "count_if", "field": "closed"},
            {"name": "denominator", "function": "count"},
        ]},
        {"type": "derive", "name": "pct", "expression": {
            "op": "percentage", "args": [FIELD("numerator"), FIELD("denominator")],
        }},
    ]}, [{"ticketNo": "ONE", "status": "Closed"}, {"ticketNo": "TWO", "status": "Assigned"},
         {"ticketNo": "THREE", "status": "Cancelled"}])
    assert result["rows"][0]["numerator"] == 1
    assert result["rows"][0]["pct"] == 33.3333


def test_provider_quota_is_reported_without_an_incorrect_ticket_fallback(monkeypatch):
    import query_engine

    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    monkeypatch.setattr(chat_orchestrator, "_call_llm", AsyncMock(side_effect=query_engine.LLMProviderUnavailable("Limit reached")))
    scope = AsyncMock()
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", scope)
    reply = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="test@neovatic.com", Bearer="test", message="What fraction are closed?", session_id="quota",
    )))
    assert reply.success is False
    assert reply.error == "model_provider_unavailable"
    scope.assert_not_awaited()


def test_boolean_counts_require_explicit_semantics():
    with pytest.raises(ValueError, match="count_if"):
        AnalysisSpec.model_validate({"actions": [
            {"type": "derive", "name": "closed", "expression": {
                "op": "eq", "args": [FIELD("status"), LITERAL("Closed")],
            }},
            {"type": "aggregate", "metrics": [
                {"name": "closed_count", "function": "count", "field": "closed"},
            ]},
        ]})


def test_unscaled_fraction_cannot_be_labelled_percentage():
    with pytest.raises(ValueError, match="Percentage outputs"):
        AnalysisSpec.model_validate({"actions": [
            {"type": "derive", "name": "closed_percent", "expression": {
                "op": "divide", "args": [LITERAL(1), LITERAL(2)],
            }},
        ]})
