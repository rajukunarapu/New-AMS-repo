import asyncio
import json
from unittest.mock import AsyncMock, patch
import pytest
from services.ticket_intent_planner import plan_ticket_request, insight_arguments


@pytest.mark.parametrize("message,output", [
    ("Which headaches keep coming back in our support queue?", {"action":"insight","tool":"common_issues"}),
    ("Pull up cases resembling an assistant that refuses to launch", {"action":"insight","tool":"similar","topic":"assistant refuses to launch"}),
    ("And the runner-up?", {"action":"insight","tool":"assignment_rank_followup","position":2}),
    ("Across every customer please", {"action":"insight","tool":"all_clients_followup"}),
    ("Has anyone written down a fix for that lot?", {"action":"insight","tool":"resolution_followup"}),
    ("I need to log a fresh incident", {"action":"create","ticket_fields":{"descriptionofTicket":"New incident"}}),
    ("What can you do?", {"action":"conversation","response":"I can help with AMS tickets."}),
])
def test_intent_uses_the_models_validated_tool_selection(message, output):
    with patch("services.ticket_intent_planner._call_llm", new=AsyncMock(return_value=json.dumps(output))) as model:
        plan = asyncio.run(plan_ticket_request(message, [], {"topic":"Joule"}))
    assert plan.action == output["action"]
    assert plan.tool == output.get("tool")
    assert message in model.await_args.args[0]


@pytest.mark.parametrize("raw", [
    None, "not json", '{"action":"insight","tool":"delete_all"}',
    '{"action":"insight"}', '{"action":"query","python":"delete files"}',
])
def test_invalid_plans_fail_closed(raw):
    with patch("services.ticket_intent_planner._call_llm", new=AsyncMock(return_value=raw)):
        with pytest.raises(ValueError):
            asyncio.run(plan_ticket_request("anything", [], {}))



def test_main_chat_uses_model_intent_for_unseen_wording_and_does_not_fallback_on_failure(monkeypatch):
    import base64
    from models.schemas import ChatRequest
    from services.chat_service import ChatService
    monkeypatch.setenv("AMS_SIMILAR_TICKETS_ENABLED", "true")
    email = "staff@neovatic.com"
    token = "h." + base64.urlsafe_b64encode(json.dumps({"email":email}).encode()).decode().rstrip("=") + ".s"
    ams = AsyncMock()
    ams.token = token
    ams.get_tickets.return_value = [{"ticketNo":"TEST9001","description":"Cannot launch assistant"}]
    async def run():
        request = ChatRequest(username=email, Bearer=token,
                              message="Which kind of trouble keeps coming back to our help desk?")
        with patch("services.chat_service.AMSApi", return_value=ams), patch(
            "services.ticket_intent_planner._call_llm",
            new=AsyncMock(return_value='{"action":"insight","tool":"common_issues"}')
        ), patch(
            "services.common_ticket_issues.llm_common_issue_report",
            new=AsyncMock(return_value=("Model-selected semantic groups", ams.get_tickets.return_value))
        ), patch("services.chat_orchestrator.run_chat_orchestrator",new=AsyncMock()) as legacy:
            response = await ChatService.process_chat(request)
            assert response.action_type == "issue_summary"
            assert response.response == "Model-selected semantic groups"
            legacy.assert_not_awaited()
        with patch("services.chat_service.AMSApi", return_value=ams), patch(
            "services.ticket_intent_planner._call_llm",new=AsyncMock(return_value=None)
        ), patch("services.chat_orchestrator.run_chat_orchestrator",new=AsyncMock()) as legacy:
            response = await ChatService.process_chat(request)
            assert not response.success and "intent model" in response.response
            legacy.assert_not_awaited()
    asyncio.run(run())



def test_creation_and_conversation_do_not_require_ticket_list_permission():
    from ams_api import AMSUnauthorized
    from models.schemas import ChatRequest
    from services.chat_service import ChatService
    from services.ticket_intent_planner import TicketPlan
    ams = AsyncMock()
    ams.get_tickets.side_effect = AMSUnauthorized("This account cannot list tickets.")
    draft = {
        "clientName":"ATG", "descriptionofTicket":"Joule unavailable", "priority":"Medium",
        "typeofticket":"Incident", "screenshort":None,
    }
    async def run():
        with patch("services.chat_service.AMSApi", return_value=ams), patch(
            "services.chat_service.plan_ticket_request",
            new=AsyncMock(return_value=TicketPlan(action="create", ticket_fields=draft))
        ), patch("services.chat_service.finalize_draft_fields", new=AsyncMock(return_value=draft)):
            response = await ChatService.process_chat(ChatRequest(
                username="creator@neovatic.com", Bearer="write-only-token",
                message="Please draft a ticket about the assistant not opening",
                session_id="write-only-creation",
            ))
            assert response.success and response.action_type == "ticket_preview"
            assert response.ticket_draft["descriptionofTicket"] == draft["descriptionofTicket"]
        ams.get_tickets.assert_not_awaited()
        with patch("services.chat_service.AMSApi", return_value=ams), patch(
            "services.chat_service.plan_ticket_request",
            new=AsyncMock(return_value=TicketPlan(action="conversation", response="I can help with AMS tickets."))
        ):
            response = await ChatService.process_chat(ChatRequest(
                username="creator@neovatic.com", Bearer="write-only-token",
                message="What can you help with?", session_id="write-only-conversation",
            ))
            assert response.success and response.action_type == "chat"
        ams.get_tickets.assert_not_awaited()
    asyncio.run(run())


def test_intent_timeout_is_bounded():
    async def delayed(*args, **kwargs):
        await asyncio.sleep(60)
    with patch("services.ticket_intent_planner._call_llm", delayed), patch(
        "services.ticket_intent_planner._PLAN_TIMEOUT_SECONDS", 0.01
    ):
        with pytest.raises(asyncio.TimeoutError):
            asyncio.run(plan_ticket_request("Find comparable cases", [], {}))


def test_retrieval_still_rejects_a_token_without_read_permission():
    from ams_api import AMSUnauthorized
    from models.schemas import ChatRequest
    from services.chat_service import ChatService
    from services.ticket_intent_planner import TicketPlan
    ams = AsyncMock()
    ams.get_tickets.side_effect = AMSUnauthorized("AMS rejected the caller token.")
    async def run():
        with patch("services.chat_service.AMSApi", return_value=ams), patch(
            "services.chat_service.plan_ticket_request",
            new=AsyncMock(return_value=TicketPlan(action="insight", tool="similar", topic="Joule"))
        ), patch.dict("os.environ", {"AMS_SIMILAR_TICKETS_ENABLED":"true"}):
            with pytest.raises(AMSUnauthorized):
                await ChatService.process_chat(ChatRequest(
                    username="creator@neovatic.com", Bearer="write-only-token",
                    message="Find comparable Joule cases", session_id="read-denied",
                ))
    asyncio.run(run())
