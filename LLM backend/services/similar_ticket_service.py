"""Caller-scoped similar-ticket search for the AMS pilot."""

import argparse
import asyncio
import hashlib
import base64
import binascii
import json
import math
import os
import re
from collections import Counter
from html import unescape
from pathlib import Path
from typing import Any, Optional

import httpx

from ams_api import load_web_config
from services.similar_ticket_vectors import SimilarTicketVectors

_REQUEST = re.compile(
    r"^\s*(?:please\s+)?(?:"
    r"(?:find|show(?: me)?|search(?: for)?|look up)\s+(?:me\s+)?"
    r"(?:similar\s+(?:tickets?|cases?|incidents?)|(?:all\s+)?(?:the\s+)?(?:tickets?|cases?|incidents?)\s+(?:similar to|related to|like))"
    r"|(?:have|has)\s+(?:we|anyone)\s+seen"
    r"|(?:any\s+)?similar\s+(?:tickets?|cases?|incidents?))\b",
    re.IGNORECASE,
)
_LEADING_CONNECTOR = re.compile(r"^(?:similar to|related to|for|to|about)\s+", re.IGNORECASE)
_CODE = re.compile(r"\b(?:[A-Z][A-Z0-9]\s?\d{3}|[A-Z]{3,}(?:_[A-Z0-9]+)+|MIGO|MIRO|SPRO)\b")
_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    "a about after again also an and any are as at be before by cannot can could error for from got "
    "have in is it issue me my of on or problem see show some that the their this to unable was were "
    "when while with without would you your".split()
)
_ABSENT = {"", "-", "n/a", "na", "nan", "none", "null", "not provided"}
_UNASSIGNED = {"unassigned", "not assigned", "no assignee"}
_GENERIC_DESCRIPTIONS = {"no description", "no description provided", "screenshot attached", "please check the issue"}
_MAX_RESULTS = 5
_BROAD_RESULTS = 50
_BROAD_REQUEST = re.compile(r"\ball\s+(?:the\s+)?(?:tickets?|cases?|incidents?)\s+(?:similar to|related to|like)\b", re.IGNORECASE)


def similar_ticket_topic(message: str) -> Optional[str]:
    """Return the topic for an explicit similarity request, including an empty topic."""
    match = _REQUEST.match(message)
    if not match:
        return None
    tail = message[match.end():].strip(" :-\t\n")
    tail = _LEADING_CONNECTOR.sub("", tail)
    if re.fullmatch(r"the\s+joule[?.!]*", tail, re.I):
        tail = "Joule"
    return re.sub(r"\s+before[?.!]*$", "", tail, flags=re.IGNORECASE).strip(" ?.!:'\"")


def _value(row: dict, *keys: str) -> Optional[str]:
    for key in keys:
        value = row.get(key)
        if isinstance(value, (str, int, float)):
            value = str(value).strip()
            if value.casefold() not in _ABSENT:
                return value
    return None


def _clean_text(value: Optional[str]) -> str:
    return " ".join(re.sub(r"<[^>]*>", " ", unescape(value or "")).split())


def _description(row: dict) -> Optional[str]:
    text = _clean_text(_value(row, "descriptionofTicket", "description"))
    if text and text.casefold().rstrip(".!") not in _GENERIC_DESCRIPTIONS:
        return text
    return None


def _ticket_keys(row: dict) -> set[str]:
    return {value.upper() for key in ("ticketNo", "ticketId") if (value := _value(row, key))}


def _tokens(text: str) -> set[str]:
    return {word for word in _WORD.findall(text.lower()) if len(word) >= 2 and word not in _STOP}


def _codes(text: str) -> set[str]:
    return {re.sub(r"\s+", "", code) for code in _CODE.findall(text.upper())}


def _rank_tickets(topic: str, tickets: list[dict], limit: int = _MAX_RESULTS) -> list[dict]:
    query_words = _tokens(topic)
    query_codes = _codes(topic)
    documents = {}
    for row in tickets:
        number = _value(row, "ticketNo", "ticketId")
        if not number:
            continue
        title = _clean_text(_value(row, "title", "name"))
        problem = _description(row)
        words = _tokens(f"{title} {problem or ''}")
        codes = _codes(f"{title} {problem or ''}") - _ticket_keys(row)
        if not words and not codes:
            continue
        key = number.upper()
        existing = documents.get(key)
        if existing is None or (problem and not _description(existing[0])):
            documents[key] = (row, words, codes)

    frequency = Counter(word for _, words, _ in documents.values() for word in words)

    def weight(word: str) -> float:
        return 1 + math.log((1 + len(documents)) / (1 + frequency[word]))

    query_norm = sum(weight(word) ** 2 for word in query_words)
    ranked = []
    for row, words, codes in documents.values():
        matched_codes = len(query_codes & codes)
        shared = query_words & words
        denominator = math.sqrt(query_norm * sum(weight(word) ** 2 for word in words))
        score = sum(weight(word) ** 2 for word in shared) / denominator if denominator else 0
        if matched_codes or (shared and len(shared) >= min(2, len(query_words)) and score >= 0.12):
            ranked.append((matched_codes, score, row))
    ranked.sort(key=lambda match: (match[0], match[1]), reverse=True)
    return [row for _, _, row in ranked[:limit]]


def _redact_for_embedding(text: str) -> str:
    return re.sub(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", "[email]", text, flags=re.IGNORECASE)


def _vector_documents(tickets: list[dict]) -> dict[str, tuple[dict, str]]:
    documents = {}
    for row in tickets:
        number = _value(row, "ticketNo", "ticketId")
        problem = _description(row) or _clean_text(_value(row, "title", "name"))
        if not number or not _tokens(problem):
            continue
        content = _redact_for_embedding(problem)[:4000]
        # Vectors can only match the same ticket and problem revision visible in AMS.
        key = number.upper()
        documents[key] = (row, content)
    return documents


async def _semantic_rank(topic: str, tickets: list[dict], limit: int) -> list[dict]:
    documents = _vector_documents(tickets)
    if not documents:
        return []
    async with httpx.AsyncClient(timeout=10.0) as client:
        legacy = {
            hashlib.sha256(f"{key}\n{text}".encode()).hexdigest(): key
            for key, (_, text) in documents.items()
        }
        store = SimilarTicketVectors(client)
        from services.ticket_index_metadata import problem_hash
        stored = await store.fetch_metadata(list(documents))
        current_keys = [
            key for key, (_, text) in documents.items()
            if stored.get(key, {}).get("text_hash") == problem_hash(text)
        ]
        legacy = {old: key for old, key in legacy.items() if key not in current_keys}
        keys = await store.search(
            _redact_for_embedding(topic)[:2000], [*current_keys, *legacy], limit
        )
        keys = [legacy.get(key, key) for key in keys]
    # Lift exact code matches over dense results for code-led searches.
    exact = []
    codes = _codes(topic)
    if codes:
        exact = [
            row for row in _rank_tickets(topic, tickets, limit)
            if codes & _codes(f"{_value(row, 'title', 'name') or ''} {_description(row) or ''}")
        ]
    matches = {}
    for row in [*exact, *(documents[key][0] for key in keys if key in documents)]:
        number = _value(row, "ticketNo", "ticketId")
        matches.setdefault(number.upper(), row)
    return list(matches.values())[:limit]


async def _backfill_export(path: Path) -> None:
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Expected an approved JSON export containing a list of AMS ticket objects.")
    documents = {key: content for key, (_, content) in _vector_documents(rows).items()}
    async with httpx.AsyncClient(timeout=30.0) as client:
        from services.ticket_index_metadata import reconcile_records
        count = await reconcile_records(SimilarTicketVectors(client), rows)
    print(f"Indexed {count} ticket vectors from {len(rows)} export rows.")


def _assignee(ticket: dict, details: Optional[list[dict]]) -> tuple[Optional[str], str]:
    direct = _value(
        ticket,
        "assignee",
        "assignedtoName",
        "assignedTo",
        "consultantName",
        "assignedConsultant",
        "responsibleBy",
        "name",
    )
    if direct and direct.casefold() in _UNASSIGNED:
        return None, "Unassigned in AMS"
    if direct and not direct.isdecimal() and "@" not in direct:
        return direct, "Assigned"

    if details is None:
        return None, "Assignee information is temporarily unavailable"
    keys = _ticket_keys(ticket)
    matching = [row for row in details if keys & _ticket_keys(row)]
    assignment_names = {
        value for row in matching if (value := _value(row, "name", "consultantName", "assignee"))
    }
    names = {
        name.casefold(): name for name in assignment_names
        if name.casefold() not in _UNASSIGNED and not name.isdecimal() and "@" not in name
    }
    ids = {
        value for row in matching if (value := _value(row, "assigintoindividual", "assignedToIndividual"))
        and value != "0" and value.casefold() not in _UNASSIGNED
    }
    if not ids and assignment_names and all(name.casefold() in _UNASSIGNED for name in assignment_names):
        return None, "Unassigned in AMS"
    if len(names) == 1 and len(ids) <= 1:
        return next(iter(names.values())), "Recorded assignee"
    if len(names) > 1 or len(ids) > 1:
        return None, "Current assignee could not be confirmed from AMS"
    if ids or direct:
        return None, "Assignment recorded, but assignee name not available"
    return None, "Assignee not recorded in AMS"


def _project_ticket(ticket: dict, details: Optional[list[dict]]) -> dict[str, Any]:
    assignee, assignment_note = _assignee(ticket, details)
    return {
        "ticketNo": _value(ticket, "ticketNo", "ticketId"),
        "clientName": _value(ticket, "clientName"),
        "typeofticket": _value(ticket, "typeofticket", "typeOfTicket", "typeofTicket", "ticketType"),
        "priority": _value(ticket, "priority"),
        "description": (_description(ticket) or "")[:300] or None,
        "title": _clean_text(_value(ticket, "title", "ticketTitle"))[:160] or None,
        "solution_excerpt": _clean_text(_value(
            ticket, "resolution", "solution", "resolutionNotes", "resolutionDetails"
        ))[:300] or None,
        "module": _value(ticket, "assigntogroup", "module"),
        "ticketStatus": _value(ticket, "ticketStatus", "status", "ticketStaus"),
        "createddate": _value(ticket, "createddate", "reportedon", "reportedDate"),
        "assignee": assignee,
        "assignment_note": assignment_note,
    }


def _markdown(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()<>|])", r"\\\1", _clean_text(value))


def _render(records: list[dict]) -> str:
    if len(records) > 5:
        return (
            f"Found **{len(records)}** ranked matches in the searchable AMS records. "
            "The table contains their recorded details. Ask about assignment, resolutions, "
            "or a ticket position to explore these results."
        )
    lines = ["### Similar AMS tickets"]
    separator = " \u2014 "
    for record in records:
        heading = f"**{_markdown(record['ticketNo'])}**"
        if record["title"]:
            heading += separator + _markdown(record["title"])
        lines.extend((
            "",
            heading,
            f"- **Description**{separator}{_markdown(record['description'] or 'Description not recorded in AMS')}",
            f"- **Group**{separator}{_markdown(record['module'] or 'Assignment group not recorded in AMS')}",
            f"- **Status**{separator}{_markdown(record['ticketStatus'] or 'Status not recorded in AMS')}",
            f"- **Reported date**{separator}{_markdown(record['createddate'] or 'Reported date not recorded in AMS')}",
            f"- **Assignee**{separator}{_markdown(record['assignee'] or record['assignment_note'])}",
            f"- **Solution**{separator}{_markdown(record['solution_excerpt'] or 'No documented solution in the available AMS record')}",
        ))
    return "\n".join(lines)


def _ams_confirmed_email(token: str) -> Optional[str]:
    """Read identity only after AMS has accepted this same bearer on a protected read."""
    try:
        _, payload, _ = token.split(".")
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (ValueError, binascii.Error):
        return None
    if not isinstance(claims, dict):
        return None
    for claim in (
        "email", "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress",
        "upn", "preferred_username", "unique_name",
        "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name", "sub",
    ):
        value = claims.get(claim)
        if isinstance(value, str) and "@" in value:
            return value.strip().casefold()
    return None


async def _rank_available(topic: str, tickets: list[dict], limit: int) -> list[dict]:
    if not tickets:
        return []
    mode = os.getenv("AMS_SIMILAR_TICKETS_MODE", "pinecone").strip().lower()
    if mode == "local":
        return await asyncio.to_thread(_rank_tickets, topic, tickets, limit)
    if mode == "pinecone":
        return await _semantic_rank(topic, tickets, limit)
    raise ValueError("Unknown similar-ticket search mode.")


def is_broad_similarity_request(message: str) -> bool:
    return bool(_BROAD_REQUEST.search(message))


if __name__ == "__main__":
    load_web_config()
    parser = argparse.ArgumentParser(description="Index an approved AMS ticket export into Pinecone.")
    parser.add_argument("approved_export", type=Path)
    args = parser.parse_args()
    try:
        asyncio.run(_backfill_export(args.approved_export))
    except httpx.HTTPError as error:
        status = f" (HTTP {error.response.status_code})" if isinstance(error, httpx.HTTPStatusError) else ""
        parser.exit(1, f"Embedding or Pinecone request failed{status}.\n")
