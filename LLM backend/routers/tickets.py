"""
routers/tickets.py - Direct AMS Ticket management and Routing endpoints (Async).
"""
 
from typing import Optional, List, Dict, Any
import logging

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from ams_api import AMSApi, AMSUnauthorized
from Module_Router import assign_group, GROUPS
from models.schemas import SimilarTicketsRequest, TicketCreateRequest, RouteModuleRequest, RouteModuleResponse, normalize_ticket_type
from services.similar_ticket_service import _clean_text, _project_ticket, _rank_available, _ticket_keys, _value
from services.ticket_insights import load_verified_ticket_scope
 
router = APIRouter(prefix="/api", tags=["Tickets & AMS Management"])
logger = logging.getLogger(__name__)
bearer_auth = HTTPBearer(auto_error=False)
 
 
def _get_ams_client(authorization: Optional[str] = None, email: Optional[str] = None) -> AMSApi:
    ams = AMSApi(email=email)
    if authorization:
        token = authorization.replace("Bearer ", "").strip()
        ams.token = token
    return ams


@router.post(
    "/tickets/similar",
    summary="Find similar AMS tickets by description",
    description="Accepts an AMS ticket payload and returns ranked matches within the caller's ticket scope.",
)
async def find_similar_tickets(
    ticket: SimilarTicketsRequest,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_auth),
    limit: int = Query(5, ge=1, le=50),
):
    if not credentials or not credentials.credentials.strip():
        raise HTTPException(status_code=401, detail="AMS Bearer token is required.")

    description = _clean_text(ticket.description)
    if not description:
        raise HTTPException(status_code=422, detail="Ticket description must not be blank.")

    ams = AMSApi()
    ams.token = credentials.credentials.strip()
    try:
        _, role, rows = await load_verified_ticket_scope(ams)
    except AMSUnauthorized as err:
        raise HTTPException(status_code=401, detail=str(err)) from err
    except (httpx.HTTPError, ValueError) as err:
        if isinstance(err, httpx.HTTPStatusError) and err.response.status_code == 403:
            raise HTTPException(status_code=403, detail="AMS denied access to tickets.") from err
        logger.warning("Unable to load AMS ticket scope (%s)", type(err).__name__)
        raise HTTPException(status_code=502, detail="Unable to load AMS tickets.") from err
    if role == "restricted":
        raise HTTPException(status_code=403, detail="Similar ticket search is unavailable for this account.")

    source = ticket.model_dump()
    source_keys = _ticket_keys(source)
    source_txn = _value(source, "txnId")
    candidates = [
        row for row in rows
        if isinstance(row, dict)
        and not (source_keys & _ticket_keys(row))
        and (source_txn is None or _value(row, "txnId") != source_txn)
    ]
    try:
        ranked = await _rank_available(description, candidates, limit)
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as err:
        logger.warning("Similar ticket retrieval failed (%s)", type(err).__name__)
        raise HTTPException(status_code=503, detail="Similar ticket search is temporarily unavailable.") from err

    return {"success": True, "count": len(ranked), "data": [_project_ticket(row, None) for row in ranked]}
 
 
@router.get(
    "/tickets",
    summary="List all AMS Tickets",
    description="Retrieves tickets from AMS using the Bearer token provided in the Authorization header."
)
async def get_tickets(
    authorization: str = Header(..., description="Bearer <token>"),
    email: Optional[str] = Query(None, description="User email (optional)")
):
    try:
        ams = _get_ams_client(authorization=authorization, email=email)
        tickets = await ams.get_tickets()
 
        # If user is an external customer, restrict tickets to their assigned company only
        if email:
            from services.chat_service import is_customer_email
            if is_customer_email(email):
                company = await ams.get_client_company_name(email)
                if not company:
                    raise HTTPException(status_code=403, detail="AMS customer organization could not be verified.")
                company_clean = company.strip().lower()
                tickets = [
                    t for t in (tickets or [])
                    if str(t.get("clientName", "")).strip().lower() == company_clean
                ]
 
        return {
            "success": True,
            "count": len(tickets) if isinstance(tickets, list) else 0,
            "data": tickets
        }
    except AMSUnauthorized as err:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(err)) from err
    except HTTPException:
        raise
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch tickets: {str(err)}"
        )
 
 
@router.get(
    "/tickets/status",
    summary="List AMS Ticket Statuses",
    description="Retrieves status list from AMS /api/Ticket/Status."
)
async def get_ticket_status(
    authorization: str = Header(..., description="Bearer <token>"),
    email: Optional[str] = Query(None, description="User email (optional)")
):
    try:
        ams = _get_ams_client(authorization=authorization, email=email)
        statuses = await ams.get_ticket_status()
        return {
            "success": True,
            "data": statuses
        }
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch ticket statuses: {str(err)}"
        )
 
 
@router.get(
    "/tickets/steps/{ticket_id}",
    summary="Get AMS Ticket Steps / Workflow",
    description="Retrieves workflow step status from AMS /api/Ticket/GetTicketSteps/{ticketId}."
)
async def get_ticket_steps(
    ticket_id: str,
    authorization: str = Header(..., description="Bearer <token>"),
    email: Optional[str] = Query(None, description="User email (optional)")
):
    try:
        ams = _get_ams_client(authorization=authorization, email=email)
        steps_data = await ams.get_ticket_steps(ticket_id)
        return {
            "success": True,
            "ticketId": ticket_id,
            "data": steps_data
        }
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch ticket steps for {ticket_id}: {str(err)}"
        )
 
 
@router.post(
    "/tickets/steps",
    summary="Get AMS Ticket Steps via Payload",
    description="Retrieves workflow step status from AMS /api/Ticket/GetTicketSteps with ticketId in body payload."
)
async def get_ticket_steps_payload(
    payload: Dict[str, Any],
    authorization: str = Header(..., description="Bearer <token>"),
    email: Optional[str] = Query(None, description="User email (optional)")
):
    ticket_id = payload.get("ticketId") or payload.get("ticket_id") or payload.get("ticketNo")
    if not ticket_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ticketId is required in payload."
        )
    try:
        ams = _get_ams_client(authorization=authorization, email=email)
        steps_data = await ams.get_ticket_steps(ticket_id)
        return {
            "success": True,
            "ticketId": ticket_id,
            "data": steps_data
        }
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch ticket steps for {ticket_id}: {str(err)}"
        )
 
 
 
@router.post(
    "/tickets/create",
    summary="Create a new Ticket in AMS",
    description="Creates a ticket directly in AMS /api/Ticket/CreateTicket. If assigntogroup is not supplied, it will be auto-classified using AI."
)
async def create_ticket(
    ticket: TicketCreateRequest,
    authorization: str = Header(..., description="Bearer <token>")
):
    try:
        reporter_email = ticket.reportedby if (ticket.reportedby and "@" in ticket.reportedby) else None
        ams = _get_ams_client(authorization=authorization, email=reporter_email)
        payload = ticket.model_dump(exclude_none=True)
       
        # Auto-classify group if not provided
        if not payload.get("assigntogroup") and payload.get("descriptionofTicket"):
            payload["assigntogroup"] = await assign_group(payload.get("descriptionofTicket", ""))
           
        from datetime import datetime
        if not payload.get("reportedon"):
            payload["reportedon"] = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        if not payload.get("reportedontime"):
            payload["reportedontime"] = datetime.now().strftime("%H:%M:%S")
        payload["typeofticket"] = normalize_ticket_type(payload.get("typeofticket"))
 
        result = await ams.create_ticket(payload)
        return {
            "success": True,
            "message": "Ticket created successfully in AMS.",
            "data": result
        }
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to create ticket: {str(err)}"
        )
 
 
@router.get(
    "/groups",
    summary="List Valid Assignment Groups / Modules",
    description="Returns the full list of valid AMS assignment groups."
)
def get_groups():
    return {
        "success": True,
        "count": len(GROUPS),
        "groups": GROUPS
    }
 
 
@router.post(
    "/route-module",
    response_model=RouteModuleResponse,
    summary="Auto-classify Assignment Group",
    description="Uses NVIDIA / Gemini LLM routing agent to classify ticket description into the correct AMS Assignment Group."
)
async def route_module(request: RouteModuleRequest):
    assigned = await assign_group(request.description)
    return RouteModuleResponse(
        description=request.description,
        assigned_group=assigned
    )
