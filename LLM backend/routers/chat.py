"""Authenticated chat entry point with a shared conversation lease and deadline."""
import asyncio
import hashlib
import logging
import time
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, status

from ams_api import AMSUnauthorized
from models.schemas import ChatRequest, ChatResponse
from services.chat_service import ChatService
from services.conversation_store import ConversationStore
from services.llm_usage import finish_request_usage, start_request_usage

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Chat & LLM Intelligence"])
REQUEST_TIMEOUT_SECONDS = 150


@router.post("/chat", response_model=ChatResponse, summary="Process Chat Query with LLM")
async def chat_endpoint(request: ChatRequest, authorization: Optional[str] = Header(None)):
    if not request.Bearer and authorization:
        request.Bearer = authorization.removeprefix("Bearer ").strip()
    if not request.Bearer or not request.Bearer.removeprefix("Bearer ").strip():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token is required.")

    started = time.monotonic()
    request_timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    deadline = started + REQUEST_TIMEOUT_SECONDS
    request_id = uuid.uuid4().hex
    # These keys contain no stored bearer token or unencrypted account identifier.
    identity = hashlib.sha256(
        (request.username.strip().casefold() + "\n" + (request.session_id or "")).encode()
    ).hexdigest()
    fingerprint = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
    store = ConversationStore()
    claimed = False
    usage_token = None
    outcome_action = None
    outcome_success = None
    try:
        while time.monotonic() < deadline:
            claimed = await asyncio.to_thread(store.claim, identity, request_id)
            if claimed:
                break
            await asyncio.sleep(0.1)
        if not claimed:
            raise HTTPException(status_code=409, detail="Another request is still processing in this conversation.")
        cached = await asyncio.to_thread(store.completed_submission, fingerprint)
        if cached:
            return ChatResponse.model_validate(cached)

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise asyncio.TimeoutError()
        usage_token = start_request_usage(request_timestamp)
        response = await asyncio.wait_for(ChatService.process_chat(request=request), timeout=remaining)
        outcome_action = response.action_type
        outcome_success = response.success
        response.request_id = request_id
        response.examined_count = response.count if response.action_type == "query" else None
        response.returned_count = len(response.data or [])
        if response.action_type == "ticket_created":
            await asyncio.to_thread(store.save_submission, fingerprint, response.model_dump(mode="json"))
        logger.info(
            "Chat request %s completed in %.2fs (action=%s success=%s records=%d).",
            request_id, time.monotonic() - started, response.action_type, response.success, response.count,
        )
        return response
    except asyncio.TimeoutError:
        outcome_action = "error"
        outcome_success = False
        logger.warning("Chat request %s exceeded its request deadline.", request_id)
        return ChatResponse(
            success=False,
            response="The request timed out. If you were submitting a ticket, check AMS before submitting again.",
            ticket_draft=request.ticket_draft, action_type="error", error="request_timeout", request_id=request_id,
        )
    except AMSUnauthorized as err:
        outcome_action = "unauthorized"
        outcome_success = False
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(err)) from err
    except HTTPException:
        outcome_action = "http_error"
        outcome_success = False
        raise
    finally:
        if usage_token is not None:
            finish_request_usage(
                usage_token,
                request_id=request_id,
                action_type=outcome_action,
                success=outcome_success,
                elapsed_ms=(time.monotonic() - started) * 1000,
            )
        if claimed:
            await asyncio.shield(asyncio.to_thread(store.release, identity, request_id))
