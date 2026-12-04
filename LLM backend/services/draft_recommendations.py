"""Optional draft recommendations. Drafts never derive state from search results."""
import copy
import os
import httpx
from ams_api import AMSUnauthorized
from models.schemas import ChatResponse
from query_engine import normalize_ticket_record, normalize_ticket_status
from services.ticket_insights import load_verified_ticket_scope, _workflow, _evidence
from services.similar_ticket_service import _assignee, _vector_documents, _value, _project_ticket, _redact_for_embedding
from services.similar_ticket_vectors import SimilarTicketVectors
from services.ticket_creator_service import TicketSessionManager, format_preview_markdown, get_missing_core_fields


async def draft_recommendations(ams, request, draft, session_key):
    if not draft:
        return ChatResponse(success=False, response="Your draft is no longer available. Please start a new draft.", action_type="draft_similar")
    preserved = copy.deepcopy(draft)
    action = request.draft_action
    if action == "resolved":
        TicketSessionManager.clear_draft(session_key)
        return ChatResponse(success=True, response="Draft cancelled. Your issue is resolved.", action_type="ticket_cancelled")
    if action in {"continue", "edit"}:
        return ChatResponse(
            success=True, response=format_preview_markdown(preserved, get_missing_core_fields(preserved))
            + ("\n\nTell me which fields to change." if action == "edit" else ""),
            ticket_draft=preserved, action_type="ticket_preview",
        )
    try:
        _, role, tickets = await load_verified_ticket_scope(ams, request.username, require_customer_opt_in=False)
        if role == "restricted":
            raise AMSUnauthorized("Your ticket scope could not be verified.")
        closed = [row for row in tickets if normalize_ticket_status(_value(row, "ticketStatus", "status", "ticketStaus")) == "closed"]
        if action == "view":
            target_id = str(request.related_ticket_id or "").strip().upper()
            row = next(
                (row for row in closed if str(_value(row, "ticketNo", "ticketId") or "").strip().upper() == target_id),
                None,
            )
            if not row:
                return ChatResponse(success=False, response="This closed ticket is unavailable to your account.", ticket_draft=preserved, action_type="draft_similar")
            steps = await _workflow(ams, row)
            evidence = _evidence(row, steps)
            record = normalize_ticket_record(row)
            for key, value in evidence.items():
                if value is not None:
                    record[key] = value
            if role == "customer":
                record["assignee"] = None
                record["assignment_note"] = "Consultant details restricted"
            else:
                assignee, note = _assignee(row, [])
                if not assignee:
                    try:
                        details = await ams.get_ticket_details(timeout=8)
                    except AMSUnauthorized:
                        raise
                    except Exception:
                        details = None
                    assignee, note = _assignee(row, details)
                if assignee:
                    record["assignee"] = assignee
                    record.pop("assignment_note", None)
                else:
                    record["assignee"] = None
                    record["assignment_note"] = note
            record["solution_documents"] = _documents(steps)
            record["_detail_view"] = True
            return ChatResponse(success=True, response="Complete recorded ticket evidence.", data=[record], count=1, ticket_draft=preserved, action_type="draft_similar")
        parts = [_value(preserved, key) for key in (
            "descriptionofTicket", "description", "issue", "problem", "problemStatement",
            "extracted_attachment_text", "attachment_text", "extractedText",
        )]
        topic = "\n".join(dict.fromkeys(part for part in parts if part))
        if not topic:
            return ChatResponse(success=True, response="Add a problem description before searching for similar tickets.", ticket_draft=preserved, action_type="draft_similar")
        documents = _vector_documents(closed)
        if not documents:
            return ChatResponse(success=True, response="No relevant closed tickets are available. You can continue creating your ticket.", ticket_draft=preserved, action_type="draft_similar", data=[])
        async with httpx.AsyncClient(timeout=20) as client:
            store = SimilarTicketVectors(client)
            store.min_score = max(store.min_score, float(os.getenv("AMS_DRAFT_SIMILAR_MIN_SCORE", "0.55")))
            from services.ticket_index_metadata import problem_hash
            stored = await store.fetch_metadata(list(documents))
            current = [key for key, (_, text) in documents.items() if stored.get(key, {}).get("text_hash") == problem_hash(text)]
            matches = await store.search(_redact_for_embedding(topic)[:4000], current, 5, with_scores=True)
        records = []
        for score, key in matches:
            row = documents[key][0]
            steps = await _workflow(ams, row)
            evidence = _evidence(row, steps)
            record = _project_ticket(row, [])
            record["title"] = _value(row, "title", "ticketTitle")
            record["similarity_score"] = score
            record["solution_excerpt"] = evidence["resolution"]
            record["solution_documents"] = _documents(steps)
            records.append(record)
        return ChatResponse(
            success=True, response="Relevant closed tickets from the searchable AMS records." if records else "No relevant closed tickets matched your draft. You can continue creating your ticket.",
            data=records, count=len(records), ticket_draft=preserved, action_type="draft_similar",
        )
    except Exception:
        return ChatResponse(success=False, response="Similar-ticket search is unavailable. Your draft is preserved. Retry or continue creating your ticket.", ticket_draft=preserved, action_type="draft_similar")


def _documents(steps):
    # These URLs are returned by the authorized AMS workflow lookup.
    documents = []
    for step in steps:
        url = _value(step, "attachmentURL", "attachmentUrl")
        if url and url.startswith("https://"):
            documents.append({"url": url, "name": _value(step, "attachmentName", "attachment") or "Consultant attachment"})
    return documents
