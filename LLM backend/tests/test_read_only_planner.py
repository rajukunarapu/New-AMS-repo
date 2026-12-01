import asyncio
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from models.schemas import ChatRequest
from services import chat_orchestrator, chat_service, read_only_planner


@pytest.fixture
def tickets():
    return [
        {"ticketNo": "ATG250001", "clientName": "ATG", "status": "Closed",
         "description": "SAP login timeout on launch", "reportedon": "2025-01-31"},
        {"ticketNo": "ATG250002", "clientName": "ATG", "status": "Open",
         "description": "SAP login times out on launch", "reportedon": "2025-02-01"},
        {"ticketNo": "ATG250003", "clientName": "ATG", "status": "Open",
         "description": "Printer offline", "reportedon": "2025-02-28"},
        {"ticketNo": "ATG250004", "clientName": "ATG", "status": "Open"},
    ]


def test_compare_periods_and_extract_workflow(tickets, monkeypatch):
    monkeypatch.setenv("AMS_SIMILAR_TICKETS_ENABLED", "true")
    monkeypatch.setenv("AMS_SIMILAR_TICKETS_MODE", "local")
    ams = AsyncMock()
    ams.get_ticket_steps.return_value = [{"status": "Closed", "resolutionNotes": "Reset SAP session"}]
    plan = {"steps": [
        {"operation": "count", "start": "2025-01-01", "end": "2025-01-31"},
        {"operation": "count", "start": "2025-02-01", "end": "2025-02-28"},
        {"operation": "compare", "left": 1, "right": 2},
        {"operation": "similar", "status": "Closed", "topic": "SAP login timeout"},
        {"operation": "workflow", "source": 4},
        {"operation": "unavailable", "subject": "Current consultant availability"},
    ]}
    response = asyncio.run(read_only_planner.execute_analysis(plan, ams, tickets + tickets[:1], "staff"))
    assert "+1 tickets" in response.response
    assert "Excluded 1 undated tickets" in response.response
    assert "Reset SAP session" in response.response
    assert "Current consultant availability" in response.response
    ams.get_ticket_steps.assert_awaited_once_with("ATG250001", timeout=8)


def test_symptoms_use_validated_excerpts_and_unique_ids(tickets, monkeypatch):
    model = AsyncMock(return_value='''{"groups":[{"members":[
        {"ticket_id":"ATG250001","quote":"SAP login timeout"},
        {"ticket_id":"ATG250002","quote":"SAP login times out"},
        {"ticket_id":"ATG250003","quote":"SAP login times out"},
        {"ticket_id":"FAKE","quote":"made up symptom"}
    ]}]}''')
    monkeypatch.setattr(read_only_planner, "_call_llm", model)
    response = asyncio.run(read_only_planner.execute_analysis(
        {"steps": [{"operation": "symptoms"}]}, AsyncMock(), tickets, "staff",
    ))
    assert "2 of 4" in response.response
    assert "FAKE" not in response.response
    assert "ATG250003" not in response.response


@pytest.mark.parametrize("steps", [
    [{"operation": "delete"}],
    [{"operation": "workflow", "source": 2}],
    [{"operation": "count", "start": "2025-02-01", "end": "2025-01-01"}],
    [{"operation": "workflow", "ticket": "ATG250001", "client": "Other"}],
    [{"operation": "count", "url": "https://example.com"}],
])
def test_disallowed_plans(steps):
    with pytest.raises(ValidationError):
        read_only_planner.AnalysisPlan.model_validate({"steps": steps})


def test_customer_workflow_restriction(tickets):
    ams = AsyncMock()
    response = asyncio.run(read_only_planner.execute_analysis(
        {"steps": [{"operation": "workflow", "ticket": "ATG250001"}]}, ams, tickets, "customer",
    ))
    assert "unavailable for this account" in response.response
    ams.get_ticket_steps.assert_not_awaited()


@pytest.mark.parametrize("mode,legacy_calls", [("off", 1), ("shadow", 1), ("on", 0)])
def test_chat_rollout_modes(mode, legacy_calls, tickets, monkeypatch):
    import query_engine

    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", mode)
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(return_value=("staff@neovatic.com", "staff", tickets)))
    monkeypatch.setattr(chat_orchestrator, "_call_llm", AsyncMock(return_value='''{
        "action":"QUERY_TICKETS","query_plan":{"aggregation":"list"},
        "analysis_plan":{"steps":[{"operation":"count","status":"Closed"},{"operation":"breakdown","dimension":"ticketStatus"}]}
    }'''))
    legacy = AsyncMock(return_value=("Existing response", tickets))
    monkeypatch.setattr(query_engine, "execute_planned_ticket_query", legacy)
    response = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="staff@neovatic.com", Bearer="token", message="How many closed and how does the overall status mix look?",
    )))
    assert response.action_type == "query"
    assert legacy.await_count == legacy_calls
    assert ("Existing response" in response.response) == bool(legacy_calls)
    assert ("1 matching tickets" in response.response) == (mode == "on")


def test_invalid_plan_uses_legacy_query(tickets, monkeypatch):
    import query_engine

    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(return_value=("staff@neovatic.com", "staff", tickets)))
    monkeypatch.setattr(chat_orchestrator, "_call_llm", AsyncMock(return_value='''{
        "action":"QUERY_TICKETS","query_plan":{"aggregation":"count"},
        "analysis_plan":{"steps":[{"operation":"workflow","source":2}]}
    }'''))
    legacy = AsyncMock(return_value=("Existing response", tickets))
    monkeypatch.setattr(query_engine, "execute_planned_ticket_query", legacy)
    response = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="staff@neovatic.com", Bearer="token", message="Count the tickets and check the workflow.",
    )))
    assert response.response == "Existing response"
    legacy.assert_awaited_once()


def test_sla_lookup_only_reads_scoped_tickets(tickets, monkeypatch):
    import sqlite3
    from tempfile import NamedTemporaryFile

    with NamedTemporaryFile(dir=".", suffix=".sqlite", delete_on_close=False) as database:
        database.close()
        monkeypatch.setenv("SLA_DB_PATH", database.name)
        monkeypatch.setenv("AMS_CHAT_SLA_READERS", "staff@neovatic.com")
        db = sqlite3.connect(database.name)
        try:
            db.execute("CREATE TABLE sla_tracker (ticket_id, sla_status, sla_deadline, last_sent_at)")
            db.executemany("INSERT INTO sla_tracker VALUES (?, ?, ?, ?)", [
                ("ATG250001", "IN_PROGRESS", "2025-02-01 10:00", None),
                ("OTHER001", "OVERDUE", "2025-02-01 10:00", None),
            ])
            db.commit()
        finally:
            db.close()
        plan = {"steps": [{"operation": "sla"}]}
        args = (plan, AsyncMock(), tickets, "staff")
        allowed = asyncio.run(read_only_planner.execute_analysis(*args, email="staff@neovatic.com"))
        denied = asyncio.run(read_only_planner.execute_analysis(*args, email="other@neovatic.com"))
    assert "2025-02-01 10:00" in allowed.response
    assert "OTHER001" not in allowed.response
    assert "unavailable for this account" in denied.response


def test_existing_insight_keeps_route_for_standalone_question(monkeypatch):
    from models.schemas import ChatResponse

    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    monkeypatch.setattr(chat_orchestrator, "_call_llm", AsyncMock(return_value='{"action":"QUERY_TICKETS"}'))
    legacy = AsyncMock(return_value=ChatResponse(success=True, response="Historical result"))
    monkeypatch.setattr(chat_service, "handle_ticket_insight", legacy)
    response = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="staff@neovatic.com", Bearer="token", message="Find similar tickets for SAP login timeout",
    )))
    assert response.response == "Historical result"
    legacy.assert_awaited_once()


def test_draft_confirmation_keeps_existing_write_route(monkeypatch):
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    monkeypatch.setattr(chat_service, "analyze_user_intent_on_draft", AsyncMock(return_value=("confirm", {})))
    monkeypatch.setattr(chat_service, "get_missing_core_fields", lambda draft: [])
    monkeypatch.setattr(chat_service, "duplicate_ticket_warning", AsyncMock(return_value=None))
    monkeypatch.setattr(chat_service, "finalize_draft_fields", AsyncMock(return_value={}))
    submit = AsyncMock(return_value={"ticketNo": "ATG250099"})
    monkeypatch.setattr(chat_service, "submit_ticket_to_ams", submit)
    planner = AsyncMock()
    monkeypatch.setattr(chat_service, "execute_analysis", planner)
    response = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="staff@neovatic.com", Bearer="token", message="Submit",
        ticket_draft={"_awaiting_confirmation": True, "clientName": "ATG"},
    )))
    assert response.action_type == "ticket_created"
    assert "ATG250099" in response.response
    submit.assert_awaited_once()
    planner.assert_not_awaited()


def test_complex_historical_question_can_use_the_new_plan(tickets, monkeypatch):
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    monkeypatch.setenv("AMS_SIMILAR_TICKETS_ENABLED", "true")
    monkeypatch.setenv("AMS_SIMILAR_TICKETS_MODE", "local")
    monkeypatch.setattr(chat_orchestrator, "_call_llm", AsyncMock(return_value='''{
        "action":"QUERY_TICKETS",
        "analysis_plan":{"steps":[
            {"operation":"similar","status":"Closed","topic":"SAP login timeout"},
            {"operation":"count","source":1}
        ]}
    }'''))
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(
        return_value=("staff@neovatic.com", "staff", tickets),
    ))
    response = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="staff@neovatic.com", Bearer="token",
        message="Find similar tickets for SAP login timeout and count the closed matches.",
    )))
    assert "ATG250001" in response.response
    assert "1 matching tickets" in response.response
    assert "ATG250002" not in response.response


def test_compare_breakdowns_by_client(tickets):
    response = asyncio.run(read_only_planner.execute_analysis({"steps": [
        {"operation": "breakdown", "dimension": "clientName", "status": "Closed"},
        {"operation": "breakdown", "dimension": "clientName", "status": "Open"},
        {"operation": "compare", "left": 1, "right": 2},
    ]}, AsyncMock(), tickets, "staff"))
    assert "ATG" in response.response
    assert "+2" in response.response
    assert "(3 vs 1)" in response.response


def test_failed_source_does_not_become_a_zero_count(tickets, monkeypatch):
    monkeypatch.setenv("AMS_SIMILAR_TICKETS_ENABLED", "false")
    response = asyncio.run(read_only_planner.execute_analysis({"steps": [
        {"operation": "similar", "topic": "SAP login timeout"},
        {"operation": "count", "source": 1},
    ]}, AsyncMock(), tickets, "staff"))
    assert "required source step is unavailable" in response.response
    assert "0 matching tickets" not in response.response


@pytest.mark.parametrize("model_reply", [
    None,
    '{"action":"CONVERSATIONAL","conversational_response":"Hello!"}',
    '{"action":"QUERY_TICKETS","query_plan":{"ticket_no":"OLD12345","semantic_search":"reported last week","date_range":{"type":"today"}}}',
])
def test_reported_last_week_prompt_routes_and_returns_matching_tickets(model_reply, monkeypatch):
    from query_engine import parse_date_range

    start, _ = parse_date_range({"type": "last_week"})
    rows = [
        {"ticketNo": "NEW12345", "clientName": "ATG", "description": "Printer offline",
         "createddate": start.isoformat()},
        {"ticketNo": "OLD12345", "clientName": "ATG", "description": "Earlier incident",
         "createddate": "2020-01-01"},
        {"ticketNo": "UND12345", "clientName": "ATG", "description": "No recorded date"},
    ]
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "off")
    monkeypatch.setattr(chat_orchestrator, "_call_llm", AsyncMock(return_value=model_reply))
    narrative = AsyncMock(return_value="Hello! How may I help?")
    monkeypatch.setattr(chat_orchestrator, "generate_dynamic_query_narrative", narrative)
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(
        return_value=("staff@neovatic.com", "staff", rows),
    ))
    response = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="staff@neovatic.com", Bearer="token",
        message="what are tickets which are reported last week",
        history=[{"role": "user", "content": "Show OLD12345"}],
    )))
    assert response.action_type == "query"
    assert [row["ticketNo"] for row in response.data] == ["NEW12345"]
    assert "Found **1** matching" in response.response
    narrative.assert_not_awaited()


@pytest.mark.parametrize("question", [
    "what is the most recuring problem last month",
    "Which were the most common reported issues last month?",
])
def test_issue_frequency_prompt_uses_last_month_even_with_general_planner_off(question, monkeypatch):
    from query_engine import parse_date_range

    start, end = parse_date_range({"type": "last_month"})
    rows = [
        {"ticketNo": "ATG250001", "clientName": "ATG", "description": "SAP login timeout",
         "reportedon": start.isoformat()},
        {"ticketNo": "ATG250002", "clientName": "ATG", "description": "SAP login times out",
         "reportedon": end.isoformat()},
        {"ticketNo": "OLD12345", "clientName": "ATG", "description": "SAP login timeout",
         "reportedon": "2020-01-01"},
    ]
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "off")
    monkeypatch.setattr(chat_orchestrator, "_call_llm", AsyncMock(
        return_value='{"action":"CONVERSATIONAL","conversational_response":"Hello!"}',
    ))
    monkeypatch.setattr(read_only_planner, "_call_llm", AsyncMock(return_value='''{"groups":[{"members":[
        {"ticket_id":"ATG250001","quote":"SAP login timeout"},
        {"ticket_id":"ATG250002","quote":"SAP login times out"}
    ]}]}'''))
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(
        return_value=("staff@neovatic.com", "staff", rows),
    ))
    response = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="staff@neovatic.com", Bearer="token", message=question,
    )))
    assert response.action_type == "query"
    assert "2 of 2" in response.response
    assert "OLD12345" not in response.response


def test_date_query_with_only_undated_records_reports_the_checked_window():
    from query_engine import execute_planned_ticket_query

    answer, records = asyncio.run(execute_planned_ticket_query(
        [{"ticketNo": "ATG250001", "clientName": "ATG", "description": "No recorded date"}],
        {"aggregation": "list"},
        "Which tickets were reported last week?",
    ))
    assert records == []
    assert "No matching tickets" in answer
    assert "through" in answer


@pytest.mark.parametrize("bad_primary", [
    TimeoutError(),
    '{"action":',
    '{"action":"UNKNOWN"}',
    '{"action":"QUERY_TICKETS","query_plan":[]}',
    '{"action":"CONVERSATIONAL","conversational_response":"Hello!"}',
])
def test_model_retry_reuses_context_and_keeps_ticket_scope(bad_primary, monkeypatch):
    import query_engine
    from services.ticket_insights import remember_query_results

    email = "fallback@neovatic.com"
    session = "provider-retry"
    rows = [
        {"ticketNo": "ATG2608001", "clientName": "ATG", "priority": "High"},
        {"ticketNo": "ATG2608002", "clientName": "ATG", "priority": "High"},
    ]
    remember_query_results(email, session, rows[:1])
    monkeypatch.setenv("MAIN_MODEL", "primary")
    monkeypatch.setenv("FALLBACK_MODELS", "backup")
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "off")
    providers = AsyncMock(side_effect=[
        bad_primary,
        '{"action":"QUERY_TICKETS","query_plan":{"priority":"High","aggregation":"count"}}',
    ])
    monkeypatch.setattr(query_engine, "_call_model_by_name", providers)
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(return_value=(email, "staff", rows)))
    response = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username=email, Bearer="token", session_id=session,
        message="How many of these tickets are high priority?",
        history=[{"sender": "user", "text": "Show last month's tickets"}],
    )))
    assert response.count == 1
    assert response.data[0]["ticketNo"] == "ATG2608001"
    primary, backup = providers.await_args_list
    assert (primary.args[0], backup.args[0]) == ("primary", "backup")
    assert primary.args[1:] == backup.args[1:]
    assert primary.kwargs == backup.kwargs
    assert "Show last month's tickets" in backup.args[1]


def test_models_exhausted_use_rule_based_ticket_lookup(monkeypatch):
    import query_engine

    monkeypatch.setenv("MAIN_MODEL", "primary")
    monkeypatch.setenv("FALLBACK_MODELS", "backup")
    providers = AsyncMock(return_value="not a plan")
    gemini = AsyncMock(return_value='{"action":"UNKNOWN"}')
    monkeypatch.setattr(query_engine, "_call_model_by_name", providers)
    monkeypatch.setattr(query_engine, "_call_gemini", gemini)
    decision = asyncio.run(chat_orchestrator.run_chat_orchestrator("Which tickets were reported last week?"))
    assert decision["action"] == "QUERY_TICKETS"
    assert decision["query_plan"]["date_range"]["type"] == "last_week"
    assert providers.await_count == 2
    gemini.assert_awaited_once()


def test_symptom_analysis_retries_invalid_evidence_and_counts_examined_tickets(tickets, monkeypatch):
    import query_engine

    monkeypatch.setenv("MAIN_MODEL", "primary")
    monkeypatch.setenv("FALLBACK_MODELS", "backup")
    providers = AsyncMock(side_effect=[
        '{"groups":[{"members":[{"ticket_id":"FAKE","quote":"Invented symptom"}]}]}',
        '''```json
        {"groups":[{"members":[
            {"ticket_id":"ATG250001","quote":"SAP login timeout"},
            {"ticket_id":"ATG250002","quote":"SAP login times out"}
        ]}]}
        ```''',
    ])
    monkeypatch.setattr(query_engine, "_call_model_by_name", providers)
    response = asyncio.run(read_only_planner.execute_analysis(
        {"steps": [{"operation": "symptoms"}]}, AsyncMock(), tickets, "staff",
    ))
    assert providers.await_count == 2
    assert response.count == 4
    assert "2 of 4" in response.response
    assert "FAKE" not in response.response


def test_symptom_service_failure_reports_coverage(tickets, monkeypatch):
    monkeypatch.setattr(read_only_planner, "_call_llm", AsyncMock(side_effect=RuntimeError("Provider unavailable")))
    response = asyncio.run(read_only_planner.execute_analysis(
        {"steps": [{"operation": "symptoms"}]}, AsyncMock(), tickets, "staff",
    ))
    assert response.count == 4
    assert "4 tickets" in response.response
    assert "3" in response.response
    assert "Please retry" in response.response


def test_slow_primary_yields_to_backup_with_attempt_budget(monkeypatch):
    import query_engine

    monkeypatch.setenv("MAIN_MODEL", "primary")
    monkeypatch.setenv("FALLBACK_MODELS", "backup")

    async def provider(model, *args, **kwargs):
        if model == "primary":
            await asyncio.sleep(1)
        return '{"groups":[]}'

    models = AsyncMock(side_effect=provider)
    monkeypatch.setattr(query_engine, "_call_model_by_name", models)
    result = asyncio.run(query_engine._call_llm(
        "same evidence", json_response=True, attempt_timeout=0.01,
        validate_response=lambda raw: raw == '{"groups":[]}',
    ))
    assert result == '{"groups":[]}'
    assert models.await_count == 2
    assert models.await_args_list[0].args[1] == models.await_args_list[1].args[1]


def test_symptom_followup_scope_contains_leading_group_only(tickets, monkeypatch):
    monkeypatch.setattr(read_only_planner, "_call_llm", AsyncMock(return_value='''{"groups":[{"members":[
        {"ticket_id":"ATG250001","quote":"SAP login timeout"},
        {"ticket_id":"ATG250002","quote":"SAP login times out"}
    ]}]}'''))
    scopes = []
    response = asyncio.run(read_only_planner.execute_analysis(
        {"steps": [{"operation": "symptoms"}]}, AsyncMock(), tickets, "staff",
        on_result_scope=scopes.append,
    ))
    assert response.count == 4
    assert {row["ticketNo"] for row in scopes[0]} == {"ATG250001", "ATG250002"}


def test_compound_comparison_goes_through_planner_by_default(tickets, monkeypatch):
    monkeypatch.delenv("AMS_CHAT_ANALYSIS_MODE", raising=False)
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(return_value=("staff@neovatic.com", "staff", tickets)))
    monkeypatch.setattr(chat_orchestrator, "_call_llm", AsyncMock(return_value='''{
        "action":"QUERY_TICKETS","analysis_plan":{"steps":[
          {"operation":"breakdown","dimension":"assigntogroup","start":"2025-01-01","end":"2025-01-31"},
          {"operation":"breakdown","dimension":"assigntogroup","start":"2025-02-01","end":"2025-02-28"},
          {"operation":"compare","left":1,"right":2}
        ]}}'''))
    for row in tickets:
        row["assigntogroup"] = "SAP-MM"
    reply = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="staff@neovatic.com", Bearer="token", session_id="period-regression",
        message="Compare tickets reported last month with the month before, grouped by assignment group. Show both counts and the change.",
    )))
    assert "SAP-MM" in reply.response
    assert "+1" in reply.response
    assert "symptom" not in reply.response.lower()


def test_customer_workflow_with_two_priorities(tickets, monkeypatch):
    monkeypatch.delenv("AMS_CHAT_ANALYSIS_MODE", raising=False)
    rows = [
        {"ticketNo":"ATG250001", "status":"WCA: Awaiting User Input", "priority":"High"},
        {"ticketNo":"ATG250002", "status":"WCA: On hold", "priority":"Very High"},
        {"ticketNo":"ATG250003", "status":"Assigned", "priority":"High"},
    ]
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(return_value=("staff@neovatic.com", "staff", rows)))
    monkeypatch.setattr(chat_orchestrator, "_call_llm", AsyncMock(return_value='''{
        "action":"QUERY_TICKETS","analysis_plan":{"steps":[
          {"operation":"workflow","status":"waiting_for_customer","priority":"High|Very High"}
        ]}}'''))
    workflow = AsyncMock(return_value=[{"remarks":"Please provide the failed transaction", "createddate":"2026-11-20T10:00:00"}])
    monkeypatch.setattr(read_only_planner, "_workflow", workflow)
    reply = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="staff@neovatic.com", Bearer="token", session_id="workflow-regression",
        message="Among High and Very High priority tickets awaiting customer input, what request is recorded in the workflow? Include ticket IDs and timestamps where available.",
    )))
    assert workflow.await_count == 2
    assert "Please provide the failed transaction" in reply.response
    assert "2026-11-20" in reply.response
    assert "ATG250003" not in reply.response


def test_standalone_historical_question_does_not_inherit_empty_results(tickets, monkeypatch):
    from services.ticket_insights import remember_query_results

    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    remember_query_results("staff@neovatic.com", "fresh-historical", [])
    monkeypatch.setattr(chat_service, "load_verified_ticket_scope", AsyncMock(
        return_value=("staff@neovatic.com", "staff", tickets),
    ))
    monkeypatch.setattr(chat_orchestrator, "_call_llm", AsyncMock(return_value='''{
        "action":"QUERY_TICKETS","analysis_plan":{"steps":[
          {"operation":"count","status":"Closed"},
          {"operation":"workflow","source":1}
        ]}}'''))
    monkeypatch.setattr(read_only_planner, "_workflow", AsyncMock(return_value=[
        {"status":"Closed", "resolutionNotes":"Reset SAP session"}
    ]))
    reply = asyncio.run(chat_service.ChatService.process_chat(ChatRequest(
        username="staff@neovatic.com", Bearer="token", session_id="fresh-historical",
        message="For SAP MM issues reported last month, find similar closed cases and show their documented resolutions. Say which parts you couldn't verify",
    )))
    assert "Reset SAP session" in reply.response
    assert "last query returned no" not in reply.response
