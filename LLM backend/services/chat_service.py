"""
services/chat_service.py - Orchestrates LLM Query Processing, Ticket Creation Lifecycle, and AMS API Integration (Async).
"""
 
import re
from typing import Dict, Any, List, Optional
from fastapi import HTTPException
from ams_api import AMSApi, AMSUnauthorized
from query_engine import process_ticket_query
from models.schemas import ChatRequest, ChatResponse
from services.classification_config import extract_requested_priorities
from services.chat_orchestrator import sanitize_and_prune_history
from services.draft_recommendations import draft_recommendations
from services.ticket_insights import duplicate_ticket_warning, handle_ticket_insight, load_verified_ticket_scope, ticket_insight_intent
from services.similar_ticket_sync import similarity_sync_worker
from services.ticket_creator_service import (
    TicketSessionManager,
    is_ticket_creation_prompt,
    is_capability_or_info_question,
    create_initial_draft,
    extract_fields_with_llm,
    finalize_draft_fields,
    get_missing_core_fields,
    analyze_user_intent_on_draft,
    format_preview_markdown,
    submit_ticket_to_ams,
    MASTER_CLIENTS
)
 
 
_customer_client_cache: Dict[str, Optional[str]] = {}
 
 
def is_customer_email(email: Optional[str]) -> bool:
    """
    Returns True if the email belongs to an external customer.
    Users with domain '@neovatic.com' are internal engineers/staff.
    """
    if not email:
        return False
    clean = str(email).strip().lower()
    if "@" not in clean:
        return False
    domain = clean.split("@")[-1].strip()
    if domain == "neovatic.com":
        return False
    if clean in ["sla@admin.com", "admin@admin.com"]:
        return False
    return True
 
 
class ChatService:
    @staticmethod
    async def process_chat(request: ChatRequest) -> ChatResponse:
        """
        Processes conversational chat queries (async):
        1. Manages multi-turn Ticket Creation drafts with field preview & intent-driven confirmation.
        2. Routes ticket retrieval & analytics queries to the LLM query intelligence engine.
        3. Restricts external customers (non-neovatic.com) to their assigned client organization only.
        """
        token = request.Bearer.replace("Bearer ", "").strip()
        session_key = TicketSessionManager.get_session_key(request.username, request.session_id)
        active_draft = request.ticket_draft or TicketSessionManager.get_draft(session_key)

        # Sanitize and prune conversation history (sliding window of max 6 turns, strips Base64 images & massive table dumps)
        request.history = sanitize_and_prune_history(request.history, max_turns=6, max_char_len=400)
 
        # Extract screenshot centrally from request or ticket_draft
        incoming_screenshot = (
            getattr(request, "screenshort", None)
            or getattr(request, "screenshot", None)
            or (request.ticket_draft.get("screenshort") if isinstance(request.ticket_draft, dict) else None)
            or (request.ticket_draft.get("screenshot") if isinstance(request.ticket_draft, dict) else None)
        )
        if incoming_screenshot and str(incoming_screenshot).strip().lower() in ["none", "null", "*none*", "*not provided*", ""]:
            incoming_screenshot = None
 
        # 1. Initialize AMS client
        ams = AMSApi(email=request.username)
        ams.token = token
 
        insight = ticket_insight_intent(request.message, active_draft=bool(active_draft))
        if insight and not incoming_screenshot:
            try:
                return await handle_ticket_insight(
                    ams, request.message, intent=insight, username=request.username,
                    session_id=request.session_id, draft=active_draft,
                )
            except AMSUnauthorized:
                raise
            except Exception:
                return ChatResponse(
                    success=False, response="AMS ticket insights are temporarily unavailable.",
                    ticket_draft=active_draft, action_type="query",
                )

        if request.draft_action:
            if request.draft_action not in {"search", "view", "continue", "edit", "resolved"}:
                raise HTTPException(status_code=400, detail="Unknown draft action.")
            if active_draft:
                TicketSessionManager.set_draft(session_key, active_draft)
            return await draft_recommendations(ams, request, active_draft, session_key)

        # 2. Check if user is an external customer (domain != neovatic.com)
        is_customer = is_customer_email(request.username)
        customer_client = None
 
        if is_customer and request.username:
            user_clean_email = request.username.strip().lower()
            if user_clean_email in _customer_client_cache:
                customer_client = _customer_client_cache[user_clean_email]
            else:
                try:
                    # Fetches client name from web.config endpoint (http://172.16.32.50/api/Ticket/GetClientNames?email=...)
                    customer_client = await ams.get_client_company_name(user_clean_email)
                    _customer_client_cache[user_clean_email] = customer_client
                except AMSUnauthorized:
                    raise
                except Exception as ex:
                    print(f"[ChatService] Could not resolve client name for {user_clean_email}: {ex}")
                    customer_client = None
 
        # 3. Set known clients list (lock to customer's client if external customer)
        if is_customer and customer_client:
            known_clients = [customer_client]
        else:
            known_clients = MASTER_CLIENTS
 
        # 4. Handle Customer Inquiries about Changing Client Name or Alternate Company Input
        if is_customer and customer_client:
            msg_clean = str(request.message or "").strip()
            msg_l = msg_clean.lower()
 
            asks_about_client_change = bool(
                re.search(r'\b(why|how|can i|could i|please|want to)\b', msg_l)
                and re.search(r'\b(change|modify|switch|update|edit|different|other)\b', msg_l)
                and re.search(r'\b(client|company|name|org|organization)\b', msg_l)
            ) or bool(
                re.search(r'\bwhy\b.*\b(not changing|can\'t change|cannot change|locked|fixed|defaulted|same)\b', msg_l)
            ) or bool(
                re.search(r'\b(change|switch)\s+(?:the\s+)?(?:client|company)(?:\s+name)?\b', msg_l)
            )
 
            matched_other_company = None
            if len(msg_clean.split()) <= 6:
                for mc in MASTER_CLIENTS:
                    if mc.strip().lower() == msg_l or (len(msg_clean) >= 2 and msg_clean.upper() == mc.upper()):
                        if mc.strip().lower() != customer_client.strip().lower():
                            matched_other_company = mc
                            break
 
            if asks_about_client_change or matched_other_company:
                company_notice = (
                    f"**Organization Restriction:** Your account (`{request.username}`) is registered under **{customer_client}**.\n\n"
                    f"For enterprise security and data privacy, all ticket creation and ticket searches are restricted strictly to **{customer_client}**. "
                    f"The client name cannot be modified to another organization"
                    + (f" (*{matched_other_company}*)." if matched_other_company else ".")
                )
 
                if active_draft:
                    missing = get_missing_core_fields(active_draft)
                    preview_md = format_preview_markdown(active_draft, missing)
                    return ChatResponse(
                        success=True,
                        response=f"{company_notice}\n\n---\n\n{preview_md}",
                        ticket_draft=active_draft,
                        action_type="ticket_preview",
                        count=0,
                        error=None
                    )
                else:
                    return ChatResponse(
                        success=True,
                        response=company_notice,
                        data=None,
                        count=0,
                        ticket_draft=None,
                        action_type="chat",
                        error=None
                    )
 
        # 5. Handle Active Ticket Creation Draft in progress
        if active_draft:
            if incoming_screenshot:
                active_draft["screenshort"] = incoming_screenshot
 
            # Enforce clientName lock for customer users
            if is_customer and customer_client:
                active_draft["clientName"] = customer_client
 
            intent, mod_fields = await analyze_user_intent_on_draft(
                user_message=request.message,
                current_draft=active_draft,
                history=request.history,
                known_clients=known_clients
            )
 
            if intent in {"clarify_confirmation", "clarify_priority"}:
                return ChatResponse(
                    success=True,
                    response=(
                        "Which priority should I use? Reply with **Very High**, **High**, **Medium**, or **Low**."
                        if intent == "clarify_priority"
                        else "Your draft is still open. Reply **Submit** to continue, **Cancel** to discard it, or tell me what to change."
                    ),
                    ticket_draft=active_draft,
                    action_type="ticket_preview",
                    count=0,
                )

            # --- User cancels ticket creation ---
            if intent == "cancel":
                TicketSessionManager.clear_draft(session_key)
                return ChatResponse(
                    success=True,
                    response="**Ticket creation cancelled.** Your ticket draft has been cleared. How else can I assist you?",
                    ticket_draft=None,
                    action_type="ticket_cancelled",
                    count=0
                )
 
            # --- User modifies fields or provides field updates ---
            elif intent == "modify" or (mod_fields and len(mod_fields) > 0):
                # Merge modified fields
                if mod_fields:
                    for k, v in mod_fields.items():
                        if v is not None:
                            active_draft[k] = v
                else:
                    updated = await extract_fields_with_llm(request.message, active_draft, known_clients)
                    for k, v in updated.items():
                        if k not in {"priority", "_user_explicit_priority", "_priority_source"} and v is not None:
                            active_draft[k] = v
 
                # Customer cannot change client name to another company
                if is_customer and customer_client:
                    active_draft["clientName"] = customer_client
 
                if incoming_screenshot:
                    active_draft["screenshort"] = incoming_screenshot
 
                active_draft = await finalize_draft_fields(
                    active_draft,
                    user_email=request.username,
                    known_clients=known_clients,
                    locked_client=customer_client if is_customer else None
                )
                if incoming_screenshot:
                    active_draft["screenshort"] = incoming_screenshot
 
                missing = get_missing_core_fields(active_draft)
                active_draft["_pending_field"] = missing[0] if missing else None
                active_draft["_awaiting_confirmation"] = (len(missing) == 0)
                TicketSessionManager.set_draft(session_key, active_draft)
 
                preview_md = format_preview_markdown(active_draft, missing)
                return ChatResponse(
                    success=True,
                    response=preview_md,
                    ticket_draft=active_draft,
                    action_type="ticket_preview",
                    count=0
                )
 
            # --- User affirms/confirms ticket creation ---
            elif intent == "confirm":
                if incoming_screenshot:
                    active_draft["screenshort"] = incoming_screenshot
 
                if is_customer and customer_client:
                    active_draft["clientName"] = customer_client
 
                missing = get_missing_core_fields(active_draft)
                if missing:
                    # Still missing essential fields
                    active_draft["_pending_field"] = missing[0]
                    active_draft["_awaiting_confirmation"] = False
                    TicketSessionManager.set_draft(session_key, active_draft)
                    preview_md = format_preview_markdown(active_draft, missing)
                    return ChatResponse(
                        success=True,
                        response=preview_md,
                        ticket_draft=active_draft,
                        action_type="ticket_preview",
                        count=0
                    )
 
                # If full draft preview was NOT shown yet or awaiting confirmation flag is missing, show preview first!
                if not active_draft.get("_awaiting_confirmation"):
                    active_draft["_pending_field"] = None
                    active_draft["_awaiting_confirmation"] = True
                    TicketSessionManager.set_draft(session_key, active_draft)
                    preview_md = format_preview_markdown(active_draft, missing)
                    return ChatResponse(
                        success=True,
                        response=preview_md,
                        ticket_draft=active_draft,
                        action_type="ticket_preview",
                        count=0
                    )
 
                try:
                    warning = await duplicate_ticket_warning(ams, request.username, request.session_id, active_draft)
                except Exception:
                    warning = None
                if warning:
                    TicketSessionManager.set_draft(session_key, active_draft)
                    return ChatResponse(
                        success=True, response=warning, ticket_draft=active_draft,
                        action_type="ticket_preview", count=0,
                    )

                # All fields ready AND preview was shown & explicitly confirmed! Submit to /api/Ticket/CreateTicket
                try:
                    finalized = await finalize_draft_fields(
                        active_draft,
                        user_email=request.username,
                        known_clients=known_clients,
                        locked_client=customer_client if is_customer else None
                    )
                    if incoming_screenshot:
                        finalized["screenshort"] = incoming_screenshot
 
                    result = await submit_ticket_to_ams(finalized, ams)
 
                    # Clear session draft
                    TicketSessionManager.clear_draft(session_key)
 
                    ticket_ref = (
                        result.get("ticketNo")
                        or result.get("ticketId")
                        or result.get("id")
                        or result.get("data", {}).get("ticketNo")
                        or result.get("message")
                        or "Created"
                    )
 
                    similarity_sync_worker.enqueue(ticket_ref)

                    success_response = (
                        f"### Ticket Created Successfully in AMS\n\n"
                        f"Your ticket has been recorded in the live AMS database.\n\n"
                        f"- **Ticket Reference / Number**: `{ticket_ref}`\n"
                        f"- **Client Name**: **{finalized.get('clientName')}**\n"
                        f"- **Assigned Group**: `{finalized.get('assigntogroup')}`\n"
                        f"- **Priority**: `{finalized.get('priority')}`\n"
                        f"- **Description**: {finalized.get('descriptionofTicket')}\n"
                        f"- **Reported By**: {finalized.get('reportedby')}\n"
                        f"- **Reported Date & Time**: `{finalized.get('reportedon')}` ({finalized.get('reportedontime')})\n\n"
                        f"*(Status: Saved to `/api/Ticket/CreateTicket`)*"
                    )
 
                    return ChatResponse(
                        success=True,
                        response=success_response,
                        data=[result] if isinstance(result, dict) else None,
                        count=1,
                        ticket_draft=None,
                        action_type="ticket_created",
                        error=None
                    )
 
                except Exception as err:
                    err_msg = str(err)
                    return ChatResponse(
                        success=False,
                        response=(
                            f"### Ticket Creation Failed\n\n"
                            f"Live AMS server returned an error: `{err_msg}`\n\n"
                            f"Your draft has been preserved. You can modify any field (e.g. *'Change priority to High'*) and try again."
                        ),
                        ticket_draft=active_draft,
                        action_type="ticket_preview",
                        count=0,
                        error=err_msg
                    )
 
            # --- Unrelated query: proceed to query engine while keeping draft ---
            else:
                pass
 
        # 5. Single-Pass Dynamic Semantic Orchestration (Zero Keyword Rules, Dynamic Responses, Zero Blind AMS Calls)
        try:
            from services.chat_orchestrator import run_chat_orchestrator
            from query_engine import execute_planned_ticket_query
 
            decision = await run_chat_orchestrator(
                user_message=request.message,
                history=request.history,
                incoming_screenshot=incoming_screenshot,
                known_clients=known_clients,
                customer_client=customer_client if is_customer else None,
                user_email=request.username
            )
 
            action = decision.get("action")
 
            # --- BRANCH 1: CONVERSATIONAL or OUT_OF_DOMAIN (Greetings, Capabilities, Small Talk, Domain Deflections) ---
            if action in ["CONVERSATIONAL", "OUT_OF_DOMAIN"]:
                chat_reply = decision.get("conversational_response") or "Hello! How can I assist you with AMS tickets or support today?"
                # Output Guardrail: prevent code block generation in conversational branch
                if "```" in chat_reply and any(k in chat_reply.lower() for k in ["```python", "```javascript", "def ", "function()", "import "]):
                    import random
                    from services.guardrails import GENERIC_CODE_DEFLECTIONS
                    chat_reply = random.choice(GENERIC_CODE_DEFLECTIONS)

                return ChatResponse(
                    success=True,
                    response=chat_reply,
                    data=None,
                    count=0,
                    ticket_draft=None,
                    action_type="chat",
                    error=None
                )
 
            # --- BRANCH 2: CREATE_TICKET (Issue reported, technical problem, error, or screenshot) ---
            elif action == "CREATE_TICKET":
                requested_priorities = extract_requested_priorities(request.message)
                if len(requested_priorities) > 1:
                    return ChatResponse(
                        success=True,
                        response="Which priority should I use?",
                        action_type="chat",
                        count=0,
                    )

                initial_draft = create_initial_draft(
                    user_email=request.username,
                    locked_client=customer_client if is_customer else None
                )
                if incoming_screenshot:
                    initial_draft["screenshort"] = incoming_screenshot
 
                # Merge pre-extracted fields from Pass 1
                extracted_fields = decision.get("ticket_fields") or {}
                for k, v in extracted_fields.items():
                    if k not in {"_user_explicit_priority", "_priority_source"} and v is not None and str(v).strip():
                        initial_draft[k] = v

                if requested_priorities:
                    initial_draft["_user_explicit_priority"] = next(iter(requested_priorities))

                # Customer client cannot be overridden by extraction
                if is_customer and customer_client:
                    initial_draft["clientName"] = customer_client
 
                # Finalize module/group mapping & client validation
                draft = await finalize_draft_fields(
                    initial_draft,
                    user_email=request.username,
                    known_clients=known_clients,
                    locked_client=customer_client if is_customer else None
                )
                if incoming_screenshot:
                    draft["screenshort"] = incoming_screenshot
 
                missing = get_missing_core_fields(draft)
                draft["_pending_field"] = missing[0] if missing else None
                draft["_awaiting_confirmation"] = (len(missing) == 0)
                TicketSessionManager.set_draft(session_key, draft)
 
                preview_md = format_preview_markdown(draft, missing)
                return ChatResponse(
                    success=True,
                    response=preview_md,
                    ticket_draft=draft,
                    action_type="ticket_preview",
                    count=0,
                    error=None
                )
 
            # --- BRANCH 3: QUERY_TICKETS (Ticket search, status, count, filtering, analytics) ---
            else:
                _, role, tickets_data = await load_verified_ticket_scope(
                    ams, request.username, require_customer_opt_in=False,
                )
                if role == "restricted":
                    raise HTTPException(status_code=403, detail="AMS customer organization could not be verified.")
                query_plan = decision.get("query_plan") or {}
                if role == "customer":
                    if not tickets_data:
                        return ChatResponse(
                            success=True, response="No tickets were found for your AMS organization.",
                            data=[], count=0, action_type="query",
                        )
                    verified_client = tickets_data[0]["clientName"]
                    target_client = query_plan.get("client")
                    if target_client and str(target_client).strip().casefold() != verified_client.strip().casefold():
                        raise HTTPException(status_code=403, detail="Ticket access is limited to your AMS organization.")
                    query_plan["client"] = verified_client

                answer_text, records_out = await execute_planned_ticket_query(
                    tickets_data=tickets_data or [],
                    query_plan=query_plan,
                    user_question=request.message,
                    history=request.history
                )
                count = len(records_out) if isinstance(records_out, list) else 0
 
                return ChatResponse(
                    success=True,
                    response=answer_text,
                    data=records_out,
                    count=count,
                    ticket_draft=None,
                    action_type="query",
                    error=None
                )
 
        except (AMSUnauthorized, HTTPException):
            raise
        except Exception as err:
            return ChatResponse(
                success=False,
                response=f"An error occurred while processing your request: {str(err)}",
                data=None,
                count=0,
                ticket_draft=None,
                action_type="query",
                error=str(err)
            )
