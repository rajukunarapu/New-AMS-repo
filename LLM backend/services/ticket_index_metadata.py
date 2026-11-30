"""Canonical, bounded Pinecone metadata derived from recorded AMS evidence."""
import hashlib
import json
from datetime import datetime, timezone

from query_engine import normalize_priority_string, normalize_ticket_status
from services.similar_ticket_service import _assignee, _clean_text, _description, _redact_for_embedding, _ticket_keys, _value

TEXT_FIELDS = {
    "title": ("title", "ticketTitle"),
    "client_name": ("clientName",),
    "tenant_id": ("tenantId", "companyId", "clientId", "cTxnid"),
    "module": ("assigntogroup", "module"),
    "category": ("category",),
    "subcategory": ("subcategory", "subCategory"),
    "ticket_type": ("typeofticket", "typeOfTicket", "ticketType"),
    "created_date": ("createddate", "reportedon", "reportedDate"),
    "updated_date": ("updateddate", "modifieddate", "updatedAt"),
    "closed_date": ("closedondate", "resolvedon", "resolvedDate"),
    "root_cause": ("rootCause", "statedRootCause", "rca"),
    "resolution": ("resolution", "solution", "resolutionNotes", "resolutionDetails", "solution_excerpt"),
    "outcome": ("outcome", "resolutionOutcome"),
    "resolved_by": ("resolvedByName", "resolverName", "resolvedBy"),
}
LIMITS = {"description": 4000, "resolution": 4000, "root_cause": 2000, "outcome": 1000}


def problem_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def ticket_metadata(row, details, text):
    number = _value(row, "ticketNo", "ticketId")
    if not number:
        raise ValueError("Ticket number is required.")
    metadata = {"schema_version": 2, "ticket_no": number.upper(), "description": _description(row) or ""}
    for field, aliases in TEXT_FIELDS.items():
        metadata[field] = _value(row, *aliases) or ""
    related = [detail for detail in details or [] if _ticket_keys(row) & _ticket_keys(detail)]
    assignee, note = _assignee(row, details)
    ids = {_value(detail, "assigintoindividual", "assignedToIndividual") for detail in related} - {None, "0"}
    metadata.update(
        consultant_name=assignee or "",
        consultant_id=next(iter(ids)) if len(ids) == 1 and assignee else "",
        assignment_note=note,
        assignment_source="AMS ticket and ticket details",
        status=normalize_ticket_status(_value(row, "ticketStatus", "status", "ticketStaus")) or "",
        priority=normalize_priority_string(_value(row, "priority")) or "",
        text_hash=problem_hash(text),
        source="AMS",
        synced_at=datetime.now(timezone.utc).isoformat(),
    )
    metadata["missing_fields"] = [name for name, value in metadata.items() if value == ""]
    for field, limit in LIMITS.items():
        value = _redact_for_embedding(_clean_text(metadata[field]))
        metadata[field + "_truncated"] = len(value) > limit
        metadata[field] = value[:limit]
    metadata["has_solution"] = bool(metadata["resolution"])
    metadata["solution_documents_json"] = json.dumps(
        [{"name": str(doc.get("name", ""))[:200], "url": str(doc["url"])[:1500]}
         for doc in row.get("solution_documents", []) if isinstance(doc, dict)
         and str(doc.get("url", "")).startswith("https://")][:5]
    )
    return metadata


async def reconcile_records(store, rows, details=None):
    from services.similar_ticket_service import _vector_documents
    documents = _vector_documents(rows)
    existing = await store.fetch_metadata(list(documents))
    metadata = {key: ticket_metadata(row, details, text) for key, (row, text) in documents.items()}
    changed = {
        key: text for key, (_, text) in documents.items()
        if existing.get(key, {}).get("embedding_model") != store.model
        or existing.get(key, {}).get("text_hash") != metadata[key]["text_hash"]
    }
    if changed:
        await store.upsert(changed, metadata=metadata)
    for key, values in metadata.items():
        if key not in changed:
            await store.update_metadata(key, values)
    return len(documents)
