import asyncio
import base64
import json
from unittest.mock import AsyncMock, patch

import pytest

from ams_api import AMSUnauthorized
from models.schemas import ChatRequest
from services.chat_orchestrator import run_chat_orchestrator
from services.chat_service import ChatService
from query_engine import detect_date_range, execute_planned_ticket_query, execute_query_plan, normalize_ticket_record
from services.guardrails import verify_and_ground_ticket_narrative
from services.ticket_insights import duplicate_ticket_warning, handle_ticket_insight, ticket_insight_intent


def _token(email):
    payload = base64.urlsafe_b64encode(json.dumps({"email": email}).encode()).decode().rstrip("=")
    return f"header.{payload}.signature"


@pytest.fixture
def ams_fixture(monkeypatch):
    monkeypatch.setenv("AMS_SIMILAR_TICKETS_ENABLED", "true")
    monkeypatch.setenv("AMS_RAG_LLM_ANSWERS_ENABLED", "false")
    monkeypatch.setenv("AMS_SIMILAR_TICKETS_MODE", "local")
    ams = AsyncMock()
    ams.token = _token("person@neovatic.com")
    ams.get_tickets.return_value = [
        {"ticketNo": "ATG2608001", "clientName": "ATG", "module": "SAP-AI",
         "status": "Closed", "description": "Joule login timeout", "resolvedBy": "Priya",
         "createddate": "2025-01-01T00:00:00", "closedondate": "2025-01-01T02:00:00"},
        {"ticketNo": "KAR2609015", "clientName": "Karamtara", "module": "SAP-AI",
         "status": "Open", "description": "Joule login timeout", "createddate": "2024-01-01"},
    ]
    ams.get_ticket_details.return_value = []
    ams.get_ticket_steps.return_value = []
    ams.get_client_company_name.return_value = "ATG"
    return ams


def test_comparison_followups_and_reported_fields(ams_fixture):
    async def run():
        async def ask(message):
            return await handle_ticket_insight(
                ams_fixture, message, intent=ticket_insight_intent(message),
                username="person@neovatic.com", session_id="comparison", draft=None,
            )
        response = await ask("Compare ATG2608001 and KAR2609015")
        assert response.count == 2
        assert "Stated root cause" in response.response
        assert "Not recorded" in response.response
        assert (await ask("Find similar tickets for Joule")).count == 2
        comparison = await ask("How did ATG and Karamtara each solve this?")
        assert "**ATG**" in comparison.response and "**Karamtara**" in comparison.response
        years = await ask("How did handling change between 2024 and 2025?")
        assert "**2024**" in years.response and "**2025**" in years.response
        assert (await ask("Show the second one in full")).count == 1
        assert (await ask("Same for ATG")).count == 1
        assert (await ask("Only open ones")).count == 0
    asyncio.run(run())


def test_staff_insights_and_customer_scope(ams_fixture, monkeypatch):
    async def run():
        async def ask(message, email="person@neovatic.com", session="analytics"):
            return await handle_ticket_insight(
                ams_fixture, message, intent=ticket_insight_intent(message),
                username=email, session_id=session, draft=None,
            )
        assert (await ask("Find similar tickets for Joule")).count == 2
        assert "Priya" in (await ask("Who has solved issues like this before?")).response
        assert "2 similar" in (await ask("Is this a recurring problem?")).response
        assert "2.0 hours" in (await ask("Average resolution time")).response
        assert not (await ask("Show recurring issues for SAP-AI")).success
        monkeypatch.setenv("AMS_RAG_MODULE_LEADS", "person@neovatic.com")
        assert "2 tickets" in (await ask("Show recurring issues for SAP-AI")).response
        monkeypatch.setenv("AMS_RAG_CUSTOMERS_ENABLED", "true")
        email = "customer@example.com"
        ams_fixture.token = _token(email)
        customer = await ask("Find similar tickets for Joule", email)
        assert [row["ticketNo"] for row in customer.data] == ["ATG2608001"]
        assert customer.data[0]["assignee"] is None
        assert not (await ask("Average resolution time", email)).success
        assert not (await ask("Compare ATG2608001 and KAR2609015", email)).success
        with pytest.raises(AMSUnauthorized):
            await ask("Find similar tickets for Joule")
    asyncio.run(run())


def test_duplicate_warning_requires_another_confirmation(ams_fixture, monkeypatch):
    monkeypatch.setenv("AMS_RAG_DUPLICATE_CHECK_ENABLED", "true")
    draft = {"clientName": "Karamtara", "descriptionofTicket": "Joule login timeout"}

    async def run():
        warning = await duplicate_ticket_warning(ams_fixture, "person@neovatic.com", "dupes", draft)
        assert "KAR2609015" in warning
        assert "ATG2608001" not in warning
        assert await duplicate_ticket_warning(ams_fixture, "person@neovatic.com", "dupes", draft) is None
    asyncio.run(run())


def test_structured_dates_totals_and_grounding():
    assert detect_date_range("Show last week's tickets")["type"] == "last_week"
    records = [{"ticketNo": f"AMS900{i}", "status": "Open"} for i in range(3)]
    normalized = [normalize_ticket_record(row) for row in records]
    _, stats = execute_query_plan(normalized, {"limit": 1})
    assert stats["filtered_count"] == 3 and stats["returned_count"] == 1
    answer, rows = asyncio.run(execute_planned_ticket_query(
        records, {"aggregation": "count", "limit": 1}, "Count open tickets"
    ))
    assert "**3**" in answer and len(rows) == 1
    assert "99" not in verify_and_ground_ticket_narrative("There are 99 matching tickets.", 3, records)
    assert "abc12345" not in verify_and_ground_ticket_narrative("Ticket abc12345 was resolved.", 3, records)


def test_main_chat_preserves_ticket_creation_and_warns_before_submission(ams_fixture, monkeypatch):
    monkeypatch.setenv("AMS_RAG_DUPLICATE_CHECK_ENABLED", "true")
    draft = {"clientName": "Karamtara", "descriptionofTicket": "Joule login timeout",
             "priority": "Medium", "typeofticket": "Incident", "_awaiting_confirmation": True}

    async def run():
        with patch("services.chat_service.AMSApi", return_value=ams_fixture), patch(
            "services.chat_service.finalize_draft_fields", new=AsyncMock(return_value=draft)
        ), patch("services.chat_service.submit_ticket_to_ams", new=AsyncMock(return_value={"ticketNo": "TEST9001"})) as submit:
            async def send():
                return await ChatService.process_chat(ChatRequest(
                    username="person@neovatic.com", Bearer=ams_fixture.token, message="Submit",
                    session_id="submit-regression", ticket_draft=draft,
                ))
            warning = await send()
            assert warning.action_type == "ticket_preview" and "KAR2609015" in warning.response
            submit.assert_not_awaited()
            completed = await send()
            assert completed.action_type == "ticket_created"
            submit.assert_awaited_once()
    asyncio.run(run())


def test_offline_p1_list_does_not_route_to_ticket_creation():
    async def run():
        with patch("services.chat_orchestrator._call_llm", new=AsyncMock(return_value=None)):
            decision = await run_chat_orchestrator(
                "Open P1s for Karamtara", known_clients=["Karamtara Engineering"],
            )
        assert decision["action"] == "QUERY_TICKETS"
        plan = decision["query_plan"]
        assert plan["priority"] == "Very High"
        assert plan["client"] == "Karamtara Engineering"
        records = [
            {"ticketNo": "TEST9001", "clientName": "Karamtara Engineering", "status": "Open", "priority": "P1"},
            {"ticketNo": "TEST9002", "clientName": "Karamtara Engineering", "status": "Closed", "priority": "P1"},
        ]
        with patch("services.chat_orchestrator.generate_dynamic_query_narrative", new=AsyncMock(return_value="AMS matches")):
            _, rows = await execute_planned_ticket_query(records, plan, "Open P1s for Karamtara")
        assert [row["ticketNo"] for row in rows] == ["TEST9001"]
    asyncio.run(run())


def test_joule_transcript_routes_all_followups_to_saved_results(ams_fixture, monkeypatch):
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "off")
    ams_fixture.get_ticket_details.return_value = [
        {"ticketId": "ATG2608001", "name": "Priya", "assigintoindividual": 7},
        {"ticketId": "KAR2609015", "name": "Nikhil", "assigintoindividual": 8},
    ]

    async def run():
        async def ask(message):
            return await ChatService.process_chat(ChatRequest(
                username="person@neovatic.com", Bearer=ams_fixture.token,
                message=message, session_id="joule-transcript",
            ))

        with patch("services.chat_service.AMSApi", return_value=ams_fixture), patch(
            "services.chat_orchestrator.run_chat_orchestrator", new=AsyncMock()
        ) as fallback:
            empty = await ask("Have we seen the SAP assistant hang during sign-in before?")
            assert empty.count == 0
            assert "no result at position 2" in (await ask("show second one in full")).response

            found = await ask("show all the tickets related to the joule")
            assert found.count == 2 and "limit 50" in found.response
            assert {row["clientName"] for row in found.data} == {"ATG", "Karamtara"}

            second = await ask("show second one in full")
            assert second.data[0]["ticketNo"] == found.data[1]["ticketNo"]

            closed = await ask("what about closed ones")
            assert [row["ticketNo"] for row in closed.data] == ["ATG2608001"]

            assigned = await ask("which tickets has assigned consutants")
            assert [(row["ticketNo"], row["assignee"]) for row in assigned.data] == [("ATG2608001", "Priya")]
            fallback.assert_not_awaited()

    asyncio.run(run())


def test_assignment_rankings_followups_deduplicate_and_recheck_scope(ams_fixture):
    ams_fixture.get_ticket_details.return_value = [
        {"ticketId": "ATG2608001", "name": "Priya", "assigintoindividual": 7},
        {"ticketId": "ATG2608001", "name": "Priya", "assigintoindividual": 7},
        {"ticketId": "KAR2609015", "name": "Nikhil", "assigintoindividual": 8},
    ]
    async def run():
        async def ask(text, session="rank-test"):
            return await handle_ticket_insight(
                ams_fixture, text, intent=ticket_insight_intent(text),
                username="person@neovatic.com", session_id=session, draft=None,
            )
        await ask("Find similar tickets for Joule")
        names = await ask("Who is assigned to those tickets?")
        assert names.count == 2
        ranked = await ask("Which consultant has the most tickets assigned among these results?")
        assert "Priya" in ranked.response and "Nikhil" in ranked.response
        assert "2 assigned tickets" not in ranked.response
        second = await ask("Who is the second most?")
        assert "Priya" in second.response and "Nikhil" not in second.response
        # An unrelated conversational request must use the existing chat handler.
        assert ticket_insight_intent("What can you help me with?") is None
        assert ticket_insight_intent("Create a ticket for a login problem") is None
        overall = await ask("Which consultant currently has the most open tickets assigned?")
        assert "Nikhil" in overall.response and "Priya" not in overall.response
        missing = await ask("Who is the second most?")
        assert "There is no consultant at position 2" in missing.response
        ams_fixture.get_tickets.return_value = ams_fixture.get_tickets.return_value[:1]
        restricted = await ask("Who is the second most?")
        assert "Nikhil" not in restricted.response
        no_context = await ask("Which consultant has the most assigned among those results?", "empty-rank-test")
        assert "Run a ticket search first" in no_context.response
    asyncio.run(run())


@pytest.mark.parametrize("question,intent", [
    ("Do these tickets have a documented resolution?", "resolution_followup"),
    ("Do those tickets have any solutions?", "resolution_followup"),
    ("What is their root cause?", "resolution_followup"),
    ("i want across all the clients", "all_clients_followup"),
    ("Search across all clients", "all_clients_followup"),
    ("Show all tickets related to Joule", "similar"),
    ("Who is assigned to those tickets?", "assigned_followup"),
    ("Who is the second most?", "assignment_rank_followup"),
    ("Only closed ones", "followup"),
    ("What about open ones?", "followup"),
    ("Show the first one in full", "followup"),
    ("Compare ATG2608001 and KAR2609015", "compare_tickets"),
    ("Compare ATG and Karamtara for Joule issues", "compare_groups"),
    ("How many open SAP-AI tickets?", None),
    ("Create a ticket for Joule", None),
    ("Set priority to Medium", None),
    ("Cancel", None),
    ("What can you help me with?", None),
])
def test_varied_questions_keep_the_correct_route(question, intent):
    assert ticket_insight_intent(question) == intent


def test_resolution_query_uses_all_saved_results_and_all_clients_preserves_status(ams_fixture):
    async def run():
        async def ask(text):
            return await handle_ticket_insight(
                ams_fixture, text, intent=ticket_insight_intent(text),
                username="person@neovatic.com", session_id="plural-resolution", draft=None,
            )
        found = await ask("Show all tickets related to Joule")
        assert found.count == 2
        response = await ask("Do these tickets have a documented resolution?")
        assert response.count == 2 and "Checked 2 tickets" in response.response
        await ask("Only closed ones")
        widened = await ask("i want across all the clients")
        assert widened.count == 1
        assert "keeping the closed status filter" in widened.response
    asyncio.run(run())


def test_standalone_breakdown_clears_prior_filters_and_counts_unique_tickets():
    records = [
        {"ticketNo": "TEST9001", "module": "SAP-AI", "status": "Open", "clientName": "ATG"},
        {"ticketNo": "TEST9001", "module": "SAP-AI", "status": "Open", "clientName": "ATG"},
        {"ticketNo": "TEST9002", "module": "SAP-AI", "status": "Closed", "clientName": "Other"},
    ]
    stale = {"ticket_no": "TEST9001", "client": "ATG", "status": "Open",
             "semantic_search": "irrelevant prior topic", "limit": 1}
    answer, rows = asyncio.run(execute_planned_ticket_query(
        records, stale, "Break down SAP-AI tickets by status"
    ))
    assert len(rows) == 2
    assert "**Open**: 1" in answer and "**Closed**: 1" in answer
    answer, rows = asyncio.run(execute_planned_ticket_query(
        records, {"aggregation": "count"}, "How many SAP-AI tickets?"
    ))
    assert "**2**" in answer and len(rows) == 2


def test_new_date_question_discards_old_ticket_and_client():
    from datetime import datetime, timedelta, timezone
    date = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    rows = [{"ticketNo": "TEST9009", "clientName": "Other", "module": "SAP-AI",
             "status": "Open", "createddate": date}]
    stale = {"ticket_no": "TEST1001", "client": "ATG", "status": "Closed"}
    with patch("services.chat_orchestrator.generate_dynamic_query_narrative", new=AsyncMock(return_value="One matching ticket")):
        _, result = asyncio.run(execute_planned_ticket_query(
            rows, stale, "Show yesterday's SAP-AI tickets"
        ))
    assert len(result) == 1 and result[0]["ticketNo"] == "TEST9009"


@pytest.mark.parametrize("mode", ["off", "shadow", "on"])
def test_date_lookup_to_consultants_and_status_is_scoped(ams_fixture, monkeypatch, mode):
    from query_engine import parse_date_range

    start, end = parse_date_range({"type": "last_month"})
    rows = [
        {"ticketNo": "ATG2608001", "clientName": "ATG", "status": "Open",
         "reportedon": end.isoformat(), "assignee": "Priya"},
        {"ticketNo": "ATG2608002", "clientName": "ATG", "status": "Closed",
         "reportedon": start.isoformat()},
        {"ticketNo": "ATG2608003", "clientName": "ATG", "status": "Closed",
         "reportedon": "2020-01-01", "assignee": "Outside Scope"},
    ]
    ams_fixture.get_tickets.return_value = rows
    ams_fixture.get_ticket_details.return_value = [{"ticketNo": "ATG2608002", "consultantName": "Anil"}]
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", mode)
    monkeypatch.setenv("AMS_SIMILAR_TICKETS_ENABLED", "false")
    monkeypatch.setattr("services.chat_service.AMSApi", lambda **kwargs: ams_fixture)
    monkeypatch.setattr("services.chat_orchestrator._call_llm", AsyncMock(return_value=None))

    async def run():
        async def ask(message, session="lookup-" + mode, email="person@neovatic.com"):
            return await ChatService.process_chat(ChatRequest(
                username=email, Bearer=_token(email), message=message, session_id=session,
            ))

        first = await ask("tickets which are reported last month")
        assert first.count == 2
        people = await ask("who are the assigned consultants to these tickets")
        assert "Priya" in people.response and "Anil" in people.response
        assert "Outside Scope" not in people.response
        assert {row["ticketNo"] for row in people.data} == {"ATG2608001", "ATG2608002"}
        count = await ask("How many of these tickets are closed?")
        assert "**1 of 2**" in count.response
        assert [row["ticketNo"] for row in count.data] == ["ATG2608002"]
        ams_fixture.get_ticket_steps.return_value = [{"status": "Closed", "resolutionNotes": "Reset the session"}]
        evidence = await ask("How were these tickets resolved?")
        assert "Reset the session" in evidence.response
        ams_fixture.get_ticket_steps.assert_awaited_once_with("ATG2608002", timeout=8)
        ams_fixture.get_tickets.return_value = rows[2:]
        missing = await ask("Who is assigned to these tickets?")
        assert "Outside Scope" not in missing.response
        isolated = await ask("How many of these tickets are closed?", session="separate-" + mode)
        assert "Which ticket results should I use?" in isolated.response

    asyncio.run(run())


def test_planner_results_feed_assignment_and_ambiguous_sets_ask_for_scope(ams_fixture, monkeypatch):
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "on")
    monkeypatch.setattr("services.chat_service.AMSApi", lambda **kwargs: ams_fixture)
    ams_fixture.get_tickets.return_value[0]["assignee"] = "Priya"
    routing = AsyncMock(side_effect=[
        '{"action":"QUERY_TICKETS","analysis_plan":{"steps":[{"operation":"count","status":"Closed"},{"operation":"records","source":1,"field":"ticketStatus"}]}}',
        '{"action":"QUERY_TICKETS","analysis_plan":{"steps":[{"operation":"assignments","scope":"previous"}]}}',
        '{"action":"QUERY_TICKETS","analysis_plan":{"steps":[{"operation":"count","status":"Closed"},{"operation":"count","status":"Open"},{"operation":"compare","left":1,"right":2}]}}',
        '{"action":"QUERY_TICKETS","analysis_plan":{"steps":[{"operation":"assignments","scope":"previous"}]}}',
    ])
    monkeypatch.setattr("services.chat_orchestrator._call_llm", routing)

    async def run():
        async def ask(message):
            return await ChatService.process_chat(ChatRequest(
                username="person@neovatic.com", Bearer=_token("person@neovatic.com"),
                message=message, session_id="planner-handoff",
            ))

        await ask("Count closed tickets and show their statuses")
        assert "Priya" in (await ask("Who is assigned to these tickets?")).response
        await ask("Compare the number of closed tickets and the number of open tickets")
        assert "Which previous ticket set" in (await ask("Who is assigned to these tickets?")).response

    asyncio.run(run())


def test_customer_cannot_read_consultant_details_from_standard_query_context(ams_fixture, monkeypatch):
    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "off")
    monkeypatch.setenv("AMS_RAG_CUSTOMERS_ENABLED", "false")
    monkeypatch.setattr("services.chat_service.AMSApi", lambda **kwargs: ams_fixture)
    monkeypatch.setattr("services.chat_orchestrator._call_llm", AsyncMock(return_value=None))

    async def run():
        async def ask(message):
            email = "customer@example.com"
            return await ChatService.process_chat(ChatRequest(
                username=email, Bearer=_token(email), message=message, session_id="customer-lookup",
            ))
        assert (await ask("Show all tickets")).count == 1
        answer = await ask("Who is assigned to these tickets?")
        assert "restricted" in answer.response
        ams_fixture.get_ticket_details.assert_not_awaited()

    asyncio.run(run())


def test_consultants_with_unconfirmed_ids_then_zero_closed_count(ams_fixture, monkeypatch):
    from services.ticket_insights import remember_query_results

    monkeypatch.setenv("AMS_CHAT_ANALYSIS_MODE", "off")
    monkeypatch.setenv("AMS_SIMILAR_TICKETS_ENABLED", "false")
    monkeypatch.setattr("services.chat_service.AMSApi", lambda **kwargs: ams_fixture)
    rows = [
        {"ticketNo": f"ATG2608{index:03}", "clientName": "ATG", "status": "Assigned",
         "assignee": "Priya" if index < 17 else None}
        for index in range(1, 26)
    ]
    rows.append({"ticketNo": "ATG2608999", "clientName": "ATG", "status": "Closed"})
    ams_fixture.get_tickets.return_value = rows
    remember_query_results("person@neovatic.com", "assignment-coverage", rows[:25])

    async def run():
        async def ask(message):
            return await ChatService.process_chat(ChatRequest(
                username="person@neovatic.com", Bearer=_token("person@neovatic.com"),
                message=message, session_id="assignment-coverage",
            ))
        answer = await ask(
            "Who are the assigned consultants to these tickets? Show each consultant’s ticket IDs "
            "and say which tickets have no confirmed assignee."
        )
        assert answer.count == 25
        assert "9 tickets have missing" in answer.response
        assert all(row["ticketNo"] in answer.response for row in rows[:25])
        assert "ATG2608999" not in answer.response
        count = await ask("“How many of these tickets are closed?”")
        assert "**0 of 25**" in count.response
        assert count.data == []

    asyncio.run(run())


@pytest.mark.parametrize("question", [
    "give me all the tickets which are having status WCA",
    "what are the high priority tickets which are paused from client side or customer awaiting",
    "what are the high priority tickets which are from client side or customer awaiting",
])
def test_customer_waiting_status_phrasings(question):
    from query_engine import requested_ticket_status, execute_query_plan, normalize_ticket_record

    status = requested_ticket_status(question)
    assert status == "waiting_for_customer"
    rows = [
        {"ticketNo": "ATG2608001", "status": "WCA: Awaiting User Input", "priority": "High (Business Impacted)"},
        {"ticketNo": "ATG2608002", "status": "WCA: On hold", "priority": "Medium"},
        {"ticketNo": "ATG2608003", "status": "Assigned", "priority": "High"},
    ]
    plan = {"detected_status_semantic": status}
    if "high priority" in question:
        plan["detected_priority"] = "High"
    frame, _ = execute_query_plan([normalize_ticket_record(row) for row in rows], plan)
    expected = {"ATG2608001"} if "high priority" in question else {"ATG2608001", "ATG2608002"}
    assert set(frame.ticketNo) == expected
