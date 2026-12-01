"""
routers/chat.py - Chat & Natural Language Query endpoint (Async).
"""

import asyncio
import hashlib
import time
from collections import OrderedDict
from typing import Optional
from fastapi import APIRouter, Header, HTTPException, status
from ams_api import AMSUnauthorized
from models.schemas import ChatRequest, ChatResponse
from services.chat_service import ChatService

_requests = OrderedDict()

router = APIRouter(prefix="/api", tags=["Chat & LLM Intelligence"])


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Process Chat Query with LLM",
    description="Accepts username, Bearer token, and message. Processes query via the LLM ticket intelligence engine."
)
async def chat_endpoint(
    request: ChatRequest,
    authorization: Optional[str] = Header(None, description="Optional Bearer token header")
):
    # If Bearer token was provided in the Authorization header instead of the body, populate it
    if not request.Bearer and authorization:
        request.Bearer = authorization.replace("Bearer ", "").strip()

    if not request.Bearer or not request.Bearer.removeprefix("Bearer ").strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token is required."
        )

    try:
        # Serialize requests for the same authenticated conversation and replay
        # completed confirmations to prevent double submission on network retries.
        identity = hashlib.sha256((request.Bearer + (request.session_id or request.username)).encode()).hexdigest()
        now = time.monotonic()
        for key in list(_requests):
            if _requests[key][1] < now and not _requests[key][0].locked():
                _requests.pop(key)
        lock, _ = _requests.setdefault(identity, (asyncio.Lock(), now + 1800))
        async with lock:
            fingerprint = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
            cached = getattr(lock, "_ams_completed", None)
            if cached and cached[0] == fingerprint:
                return cached[1]
            response = await ChatService.process_chat(request=request)
            if response.action_type == "ticket_created":
                lock._ams_completed = (fingerprint, response)
            return response
    except AMSUnauthorized as err:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(err)) from err
