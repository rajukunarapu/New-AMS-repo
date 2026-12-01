import asyncio
import copy
from unittest.mock import AsyncMock, patch
from models.schemas import ChatRequest
from services.draft_recommendations import draft_recommendations
from services.similar_ticket_service import _vector_documents


def test_closed_recommendations_preserve_entire_draft_and_attachments():
    draft = {"descriptionofTicket": "Joule icon missing", "priority": "Medium",
             "screenshort": "data:image/png;base64,AAAA", "attachments": [{"name": "problem.pdf"}],
             "category": "SAP", "subcategory": "AI", "extracted_attachment_text": "Assistant missing"}
    original = copy.deepcopy(draft)
    rows = [
        {"ticketNo": "TEST9001", "description": "Joule icon missing", "status": "Closed"},
        {"ticketNo": "TEST9002", "description": "Joule icon missing", "status": "Open"},
        {"ticketNo": "TEST9003", "description": "Joule icon missing", "status": "Inprocess"},
    ]
    ams = AsyncMock()
    ams.get_ticket_steps.return_value = []
    key = next(iter(_vector_documents(rows[:1])))
    async def run():
        request = ChatRequest(username="person@neovatic.com", Bearer="test", message="Search", draft_action="search")
        with patch("services.draft_recommendations.load_verified_ticket_scope", new=AsyncMock(return_value=("person@neovatic.com", "staff", rows))), patch(
            "services.draft_recommendations.SimilarTicketVectors"
        ) as store:
            from services.ticket_index_metadata import problem_hash
            content = _vector_documents(rows[:1])[key][1]
            store.return_value.fetch_metadata = AsyncMock(return_value={key: {"text_hash": problem_hash(content)}})
            store.return_value.min_score = 0.35
            store.return_value.search = AsyncMock(return_value=[(0.8, key)])
            response = await draft_recommendations(ams, request, draft, "test")
            assert response.ticket_draft == original == draft
            assert [row["ticketNo"] for row in response.data] == ["TEST9001"]
            assert response.data[0]["similarity_score"] == 0.8
            assert len(store.return_value.search.await_args.args[1]) == 1
            request.draft_action = "continue"
            continued = await draft_recommendations(ams, request, draft, "test")
            assert continued.action_type == "ticket_preview"
            assert continued.ticket_draft == original
    asyncio.run(run())


def test_failure_keeps_attachment_payload_and_no_write():
    draft = {"descriptionofTicket": "Joule problem", "screenshort": "original-file-bytes"}
    request = ChatRequest(username="person@neovatic.com", Bearer="test", message="Search", draft_action="search")
    ams = AsyncMock()
    with patch("services.draft_recommendations.load_verified_ticket_scope", new=AsyncMock(side_effect=RuntimeError())):
        result = asyncio.run(draft_recommendations(ams, request, draft, "failure"))
    assert not result.success
    assert result.ticket_draft == draft
    ams.create_ticket.assert_not_awaited()


def test_submit_after_search_uses_original_attachment():
    from services.chat_service import ChatService
    draft = {"clientName": "ATG", "descriptionofTicket": "Joule icon missing", "priority": "Medium",
             "typeofticket": "Incident", "_awaiting_confirmation": True, "screenshort": "original-image"}
    ams = AsyncMock()
    request = ChatRequest(username="person@neovatic.com", Bearer="test", message="Submit", ticket_draft=draft)
    async def run():
        with patch("services.chat_service.AMSApi", return_value=ams), patch(
            "services.chat_service.finalize_draft_fields", new=AsyncMock(return_value=draft)
        ), patch("services.chat_service.duplicate_ticket_warning", new=AsyncMock(return_value=None)), patch(
            "services.chat_service.submit_ticket_to_ams", new=AsyncMock(return_value={"ticketNo": "TEST9009"})
        ) as submit:
            result = await ChatService.process_chat(request)
            assert result.action_type == "ticket_created"
            assert submit.await_args.args[0]["screenshort"] == "original-image"
    asyncio.run(run())
