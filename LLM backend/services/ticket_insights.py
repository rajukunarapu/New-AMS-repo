"""Deterministic, access-scoped ticket insights for Neo AI."""

import asyncio
import hashlib
import json
import os
import re
import time
from collections import Counter, OrderedDict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from ams_api import AMSApi, AMSUnauthorized
from models.schemas import ChatResponse
from query_engine import _OPEN_STATUSES, execute_query_plan, get_dataset_metadata, heuristic_query_plan, normalize_ticket_record, normalize_ticket_status, safe_parse_datetime
from services.similar_ticket_service import (
    _ams_confirmed_email, _description, _markdown, _project_ticket, _rank_available, _rank_tickets,
    _render, _ticket_keys, _tokens, _value, is_broad_similarity_request, similar_ticket_topic,
)

_ID = re.compile(r"\b[A-Z]{2,8}[-_]?[0-9]{4,12}\b", re.I)
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_GROUP_COMPARE = re.compile(r"\b(?:compare|how did)\b.*\b(?:between|versus|vs\.?|and|each)\b", re.I)
_EXPERT = re.compile(r"\b(?:find experts?|who (?:has )?(?:solved|resolved|handled|worked on).*(?:like this|similar|before))\b", re.I)
_RECUR = re.compile(r"\b(?:recurring problem|is this recurring|check recurrence|how (?:many times|often) (?:has|did) this)\b", re.I)
_CLUSTERS = re.compile(r"\b(?:recurring issues|systemic issues|issue clusters)\b", re.I)
_STATS = re.compile(r"\b(?:average (?:ticket )?resolution time|(?:which|who).*resolved the most tickets|consultant workload|tickets per (?:consultant|module|month|year))\b", re.I)
_FOLLOWUP = re.compile(
    r"^(?:show (?:me )?(?:the )?(first|second|third|fourth|fifth|\d+)(?: one)?(?: in full)?"
    r"|(?:only |what about (?:the )?)(closed|open|resolved)(?: ones| tickets)?"
    r"|same for (.+?))[?.!]*$", re.I,
)
_ASSIGNED_FOLLOWUP = re.compile(
    r"^(?:which (?:of (?:these|those)|tickets?)(?: tickets?)? (?:have|has|are assigned to) "
    r"|(?:show(?: me)?|list) (?:the |only )?(?:tickets? with )?)"
    r"(?:(?:an? |assigned )*(?:consultants?|consutants?|assignees?)|assigned (?:ones|tickets?))[?.!]*$",
    re.I,
)
_WHO_ASSIGNED = re.compile(
    r"(?:who (?:is|are|got|was|were) assigned to|assignees? for|"
    r"who (?:is|are|was|were) (?:the )?assigned consultants? (?:to|for)) "
    r"(?:these|those)(?: tickets| results)?[?.!]*", re.I,
)
_RESULT_STATUS_COUNT = re.compile(
    r"(?:how many of|count) (?:these|those)(?: tickets| results)? "
    r"(?:are |were )?(open|closed|resolved|pending|in progress)[?.!]*", re.I,
)
_ASSIGNMENT_RANK = re.compile(
    r"\b(?:which consultant|who|rank consultants|consultant workload|tickets per consultant)\b"
    r".*\b(?:assigned|assignment|workload|most|number of tickets|per consultant)\b"
    r"|\btickets per consultant\b|\bconsultant workload\b", re.I,
)
_RANK_NEXT = re.compile(r"^(?:who is|show(?: me)?|what about) (?:the )?(second|third|fourth|fifth)(?: most| highest)?[?.!]*$", re.I)
_RESULT_REFERENCE = re.compile(r"\b(?:these|those|these results|those results|among them|among the results)\b", re.I)


_RESOLUTION_QUERY = re.compile(
    r"\b(?:these|those|they|their|them)\b.*\b(?:resolution|solution|fix|root cause|outcome)s?\b"
    r"|\b(?:resolution|solution|fix|root cause|outcome)s?\b.*\b(?:these|those|their|them)\b"
    r"|\bhow (?:were|was|are|did)\b.*\b(?:these|those|they|them)\b.*\b(?:resolved|fixed|resolve|fix)\b", re.I,
)
_ALL_CLIENTS = re.compile(r"^(?:i want |show(?: me)? |search |what about )?(?:these |those |tickets |results )?(?:across |for |from )?all (?:the )?clients[?.!]*$", re.I)
_TERMINAL = {"closed", "resolved", "completed"}
_NO_MATCH = "No similar past tickets found in the available AMS records."
_SEARCH_CAP = 50


@dataclass(frozen=True)
class SearchContext:
    topic: str
    result_ids: tuple[str, ...]
    expires: float
    client: str | None = None
    status: str | None = None
    structured: bool = False
    ambiguous: bool = False


def ticket_insight_intent(message: str, *, active_draft: bool = False) -> str | None:
    text = message.strip().strip('"“”').strip()
    if not active_draft and _RESULT_STATUS_COUNT.fullmatch(text):
        return "result_status_count"
    if not active_draft and _RESOLUTION_QUERY.search(text):
        return "resolution_followup"
    if not active_draft and _ALL_CLIENTS.fullmatch(text):
        return "all_clients_followup"
    if _RANK_NEXT.fullmatch(text) and not active_draft:
        return "assignment_rank_followup"
    if _WHO_ASSIGNED.fullmatch(text):
        return "assigned_followup"
    if _ASSIGNMENT_RANK.search(text):
        return "assignment_rank"
    if re.match(r"^compare\b", text, re.I) and len(_ID.findall(text)) >= 2:
        return "compare_tickets"
    if _GROUP_COMPARE.search(text):
        return "compare_groups"
    if _EXPERT.search(text):
        return "experts"
    if _CLUSTERS.search(text):
        return "clusters"
    if _RECUR.search(text):
        return "recurrence"
    if _STATS.search(text):
        return "stats"
    if _ASSIGNED_FOLLOWUP.fullmatch(text) and not active_draft:
        return "assigned_followup"
    if _FOLLOWUP.fullmatch(text) and not active_draft:
        return "followup"
    if similar_ticket_topic(text) is not None:
        return "similar"
    return None


def _reply(text, draft, rows=None, *, success=True):
    return ChatResponse(success=success, response=text, data=rows, count=len(rows or []),
                        ticket_draft=draft, action_type="query")


def _config_enabled(name):
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes"}


async def load_verified_ticket_scope(ams, username=None, *, require_customer_opt_in=True):
    rows = await ams.get_tickets(timeout=10)
    email = _ams_confirmed_email(ams.token or "")
    if not email or (username is not None and email != username.strip().casefold()):
        raise AMSUnauthorized("AMS identity could not be verified.")
    domain = email.rsplit("@", 1)[-1]
    if domain == "neovatic.com" or email in {"sla@admin.com", "admin@admin.com"}:
        leads = {entry.strip().casefold() for entry in os.getenv("AMS_RAG_MODULE_LEADS", "").split(",") if entry.strip()}
        return email, "lead" if email in leads else "staff", rows
    if require_customer_opt_in and not _config_enabled("AMS_RAG_CUSTOMERS_ENABLED"):
        return email, "restricted", []
    company = await ams.get_client_company_name(email)
    if not company:
        return email, "restricted", []
    name = company.strip().casefold()
    return email, "customer", [row for row in rows if (_value(row, "clientName") or "").casefold() == name]


def _key(row):
    return (_value(row, "ticketNo", "ticketId") or "").upper()


def _status(row):
    return normalize_ticket_status(_value(row, "ticketStatus", "status", "ticketStaus"))


def _year(row):
    date = safe_parse_datetime(_value(row, "createddate", "reportedon", "reportedDate"))
    return str(date.year) if date else None


def _remember(key, topic, rows, client=None, status=None, *, structured=False, ambiguous=False):
    from services.conversation_store import ConversationStore, ReadResult

    references = tuple(dict.fromkeys(ref for row in rows if (ref := _key(row))))
    ConversationStore().save(*key, ReadResult(
        ticket_ids=list(references), topic=topic or "", client=client, status=status,
        structured=structured, ambiguous=ambiguous,
    ))


def _context(key):
    from services.conversation_store import ConversationStore

    saved = ConversationStore().load(*key)
    if saved is None:
        return None
    return SearchContext(saved.topic, tuple(saved.ticket_ids), time.monotonic() + 1800,
                         saved.client, saved.status, saved.structured, saved.ambiguous)


def remember_query_results(email, session_id, rows):
    _remember((email, session_id or ""), "", rows or [], structured=True, ambiguous=rows is None)


def previous_result_scope(email, session_id, tickets):
    state = _context((email, session_id or ""))
    if not state or state.ambiguous:
        return None
    visible = {_key(row): row for row in tickets}
    return [visible[ref] for ref in state.result_ids if ref in visible]


def references_previous_results(text):
    return bool(re.search(
        r"\b(?:(?:these|those) (?:tickets|results)|(?:these|those) (?:ones|cases)|"
        r"(?:of|among) (?:these|those|them)|among the results|"
        r"tickets (?:support|supporting|behind) (?:the )?most common issue)\b", text, re.I,
    ))


def _topic(text, state):
    topic = similar_ticket_topic(text)
    if topic is None:
        suffix = re.search(r":\s*(.+)$|\b(?:about|for)\s+(.+?)[?.!]*$", text, re.I)
        topic = next((part for part in suffix.groups() if part), "") if suffix else ""
    if topic.strip().casefold() in {"", "it", "this", "that", "this issue", "this ticket", "this problem"}:
        return state.topic if state else ""
    return topic


def _client_matches(text, tickets):
    names = sorted({_value(row, "clientName") for row in tickets} - {None}, key=len, reverse=True)
    matched = []
    remaining = text
    for name in names:
        pattern = r"(?<!\w)" + re.escape(name) + r"(?!\w)"
        if re.search(pattern, remaining, re.I):
            matched.append(name)
            remaining = re.sub(pattern, " ", remaining, flags=re.I)
    for alias in re.findall(r"\b[\w-]{3,}\b", remaining):
        candidates = [name for name in names if name.lower().startswith(alias.lower())]
        if len(candidates) == 1 and candidates[0] not in matched:
            matched.append(candidates[0])
    return matched


def _solver(row):
    value = _value(row, "resolvedByName", "resolverName", "resolvedBy")
    return value if value and "@" not in value and not value.isdecimal() else None


async def _workflow(ams, row, *, raise_on_error=False):
    try:
        response = await ams.get_ticket_steps(_key(row), timeout=8)
    except Exception:
        if raise_on_error:
            raise
        return []
    if isinstance(response, dict):
        response = next((response[key] for key in ("data", "result", "steps") if isinstance(response.get(key), list)), [])
    return [step for step in response if isinstance(step, dict)] if isinstance(response, list) else []


def _evidence(row, steps):
    terminal = [step for step in steps if _status(step) in _TERMINAL]
    all_sources = [row, *terminal]
    resolution_fields = ("resolution", "solution", "resolutionSteps", "resolutionNotes", "resolutionDetails")
    resolution_sources = [*terminal, row] if row.get("resolution_truncated") else all_sources
    problem = _description(row)
    if row.get("description_truncated"):
        problem = next((_description(step) for step in steps if _description(step)), problem)
    return {
        "ticketNo": _key(row),
        "problem": problem,
        "root_cause": next((v for source in all_sources if (v := _value(source, "rootCause", "statedRootCause", "rca"))), None),
        "resolution": next((v for source in resolution_sources if (v := _value(source, *resolution_fields))), None),
        "closing_note": next((v for step in terminal if (v := _value(step, "remarks", "closingRemarks"))), None),
        "outcome": next((v for source in all_sources if (v := _value(source, "outcome", "resolutionOutcome"))), None),
        "ticketStatus": _value(row, "ticketStatus", "status", "ticketStaus"),
    }


async def _compare(ams, rows, draft, *, include_workflow=True):
    steps = await asyncio.gather(*(_workflow(ams, row) for row in rows)) if include_workflow else [[] for row in rows]
    records = [{**_project_ticket(row, []), **_evidence(row, workflow)} for row, workflow in zip(rows, steps)]
    lines = ["### AMS ticket evidence"]
    for record in records:
        lines.extend(["", f"**{_markdown(record['ticketNo'])}**"])
        for label, key in (("Problem", "problem"), ("Stated root cause", "root_cause"),
                           ("Resolution", "resolution"), ("Closing note", "closing_note"),
                           ("Outcome", "outcome"), ("Status", "ticketStatus")):
            lines.append(f"- **{label}**: {_markdown(record[key] or 'Not recorded in the available AMS evidence')}")
    return _reply("\n".join(lines), draft, records)


async def _details(ams):
    try:
        return await ams.get_ticket_details(timeout=8)
    except Exception:
        return None


def _coverage(rows, field):
    return Counter(field(row) or "Unknown" for row in rows)


def _recurrence(rows, draft):
    count = len(rows)
    qualifier = "At least " if count == _SEARCH_CAP else ""
    lines = [f"{qualifier}{count} similar tickets matched in the searchable AMS records."]
    for label, field in (
        ("Client", lambda row: _value(row, "clientName")),
        ("Module", lambda row: _value(row, "assigntogroup", "module")),
        ("Year", _year), ("Status", _status),
    ):
        lines.extend(["", f"**{label}**"])
        lines.extend(f"- {_markdown(name)}: {total}" for name, total in _coverage(rows, field).most_common())
    return _reply("\n".join(lines), draft, [_project_ticket(row, []) for row in rows])


async def _experts(ams, rows, draft):
    resolved = [row for row in rows if _status(row) in _TERMINAL]
    candidates = resolved[:10]
    details = await _details(ams)
    steps = await asyncio.gather(*(_workflow(ams, row) for row in candidates))
    summaries = {}
    for row, workflow in zip(candidates, steps):
        person = _solver(row) or next((name for step in workflow if _status(step) in _TERMINAL and (name := _solver(step))), None)
        if not person and details:
            direct = {_solver(detail) for detail in details if _ticket_keys(row) & _ticket_keys(detail)} - {None}
            person = next(iter(direct)) if len(direct) == 1 else None
        if person:
            label = person
        else:
            assignment = _project_ticket(row, details)
            group = assignment["module"] or "Team not recorded"
            label = (
                f"{assignment['assignee']} (recorded assignee; solver unavailable)"
                if assignment["assignee"] else f"{group} (confirmed solver unavailable)"
            )
        summaries.setdefault(label, []).append(_key(row))
    lines = [f"### People and teams on comparable resolved tickets",
             f"Reviewed {len(candidates)} of {len(resolved)} terminal matches in the retrieved set."]
    lines.extend(f"- **{_markdown(label)}**: {', '.join(map(_markdown, ids))}" for label, ids in summaries.items())
    if not candidates:
        lines.append("No resolved examples were available in the matching tickets.")
    return _reply("\n".join(lines), draft)


def _structured_rows(text, rows):
    if not rows:
        return []
    normalized = [normalize_ticket_record(row) for row in rows]
    plan = heuristic_query_plan(text, get_dataset_metadata(normalized))
    for field in ("semantic_text_search", "semantic_keywords", "detected_assignee", "detected_reporter", "group_by_field", "limit"):
        plan[field] = None
    filtered, _ = execute_query_plan(normalized, plan)
    return filtered.to_dict(orient="records")


async def _stats(ams, text, rows, draft):
    rows = _structured_rows(text, rows)
    if "resolution time" in text.lower():
        durations = []
        for row in rows:
            start = safe_parse_datetime(_value(row, "createddate", "reportedon"))
            end = safe_parse_datetime(_value(row, "closedondate", "resolvedon", "resolvedDate"))
            if start and end and end >= start and _status(row) in _TERMINAL:
                durations.append((end - start).total_seconds() / 3600)
        if durations:
            return _reply(f"Average elapsed time from report to recorded resolution or closure is **{sum(durations) / len(durations):.1f} hours**, across {len(durations)} of {len(rows)} tickets.", draft)
        return _reply("No matching tickets contain both a report time and a verified resolution or closure time.", draft)
    if re.search(r"resolved the most", text, re.I):
        counts = Counter(person for row in rows if _status(row) in _TERMINAL and (person := _solver(row)))
        if not counts:
            return _reply("AMS did not record a confirmed resolver for the matching tickets.", draft)
        heading = "Confirmed resolutions in the available AMS records"
    else:
        people = await _details(ams) if re.search(r"\bconsultant\b", text, re.I) else []
        fields = {
            "module": lambda row: _value(row, "assigntogroup", "module"),
            "year": _year,
            "month": lambda row: (_value(row, "createddate", "reportedon") or "")[:7],
            "consultant": lambda row: _project_ticket(row, people)["assignee"],
        }
        group = re.search(r"\bper (module|year|month|consultant)\b", text, re.I)
        counts = _coverage(rows, fields[group[1].lower() if group else "consultant"])
        heading = "Ticket counts in the available AMS records"
    lines = [f"### {heading}"]
    lines.extend(f"- {_markdown(name)}: {count}" for name, count in counts.most_common())
    return _reply("\n".join(lines) if counts else "No matching tickets found.", draft)


def _clusters(rows, draft):
    clusters = []
    for row in rows:
        words = _tokens(_description(row) or "")
        if len(words) < 2:
            continue
        for shared, members in clusters:
            intersection = words & shared
            if len(intersection) >= 2 and len(intersection) / len(words | shared) >= 0.4:
                shared.intersection_update(words)
                members.append(row)
                break
        else:
            clusters.append((set(words), [row]))
    repeated = sorted((cluster for cluster in clusters if len(cluster[1]) > 1), key=lambda item: -len(item[1]))
    if not repeated:
        return _reply("No repeated wording clusters were found in the selected AMS records.", draft)
    lines = ["### Recurring issue clusters based on shared description terms"]
    for terms, members in repeated[:10]:
        ids = ", ".join(_markdown(_key(row)) for row in members[:5])
        lines.append(f"- **{_markdown(', '.join(sorted(terms)[:6]))}**: {len(members)} tickets ({ids})")
    return _reply("\n".join(lines), draft)


async def _assignment_ranking(ams, text, tickets, state, key, draft, followup=False):
    from services.conversation_store import ConversationStore

    scoped = False
    if followup:
        saved = ConversationStore().load(*key)
        ranking = saved.filters.get("ranking") if saved else None
        if not ranking:
            return _reply("Ask for consultant assignment counts first so I know which ranking you mean.", draft)
        ids, open_only = ranking["ids"], ranking["open_only"]
    else:
        scoped = bool(_RESULT_REFERENCE.search(text))
        if scoped and not state:
            return _reply("Run a ticket search first so I know which results to count.", draft)
        ids = state.result_ids if scoped else tuple(_key(row) for row in _structured_rows(text, tickets))
        open_only = bool(re.search(r"\bopen\b", text, re.I))
    visible = { _key(row): row for row in tickets }
    selected = [visible[ref] for ref in ids if ref in visible]
    if open_only:
        selected = [row for row in selected if _status(row) in _OPEN_STATUSES]
    if scoped:
        from services.classification_config import extract_requested_priorities
        from query_engine import requested_ticket_status

        priorities = list(extract_requested_priorities(text, query_filter=True))
        status = requested_ticket_status(text)
        frame, _ = execute_query_plan([normalize_ticket_record(row) for row in selected], {
            "detected_priorities": priorities,
            "detected_status_semantic": status if status != "allocated" else None,
        })
        selected = frame.to_dict(orient="records")
    details = await _details(ams)
    groups = {}
    records = []
    unknown = []
    for row in selected:
        record = _project_ticket(row, details)
        records.append(record)
        name = record["assignee"]
        if not name:
            unknown.append(_markdown(_key(row)))
            continue
        person = name.casefold()
        groups.setdefault(person, {"name": name, "ids": []})["ids"].append(_key(row))
    ordered = sorted(groups.values(), key=lambda entry: (-len(entry["ids"]), entry["name"].casefold()))
    remember_query_results(key[0], key[1], selected)
    saved = ConversationStore().load(*key)
    saved.kind = "assignments"
    saved.filters["ranking"] = {"ids": saved.ticket_ids, "open_only": open_only}
    ConversationStore().save(*key, saved)
    scope = "open tickets" if open_only else "tickets"
    lines = [f"Consultant assignment counts across {len(selected)} accessible {scope}."]
    lines.append(f"{len(unknown)} tickets have missing, unnamed, or conflicting assignees.")
    if unknown:
        lines.append(f"**No confirmed assignee** — {', '.join(unknown)}")
    if details is None:
        lines.append("AMS assignment details are temporarily unavailable; only direct ticket assignments could be counted.")
    if followup:
        position = ("second", "third", "fourth", "fifth").index(_RANK_NEXT.fullmatch(text.strip())[1].lower()) + 2
        if position > len(ordered):
            lines.append(f"Only {len(ordered)} consultants have recorded assignments in this scope. There is no consultant at position {position}.")
            return _reply("\n\n".join(lines), draft)
        ordered = ordered[position - 1:position]
    for entry in ordered:
        refs = ", ".join(_markdown(ref) for ref in entry["ids"])
        lines.append(f"- **{_markdown(entry['name'])}**: {len(entry['ids'])} assigned tickets ({refs})")
    if not ordered:
        lines.append("No named consultant assignment could be established for these tickets.")
    return _reply("\n\n".join(lines), draft, records)


async def handle_ticket_insight(ams: AMSApi, text, *, intent, username, session_id, draft):
    prior = _context((username.strip().casefold(), session_id or ""))
    structured_followup = prior and prior.structured and (
        intent in {"followup", "assigned_followup", "resolution_followup", "assignment_rank_followup"}
        or intent == "assignment_rank" and _RESULT_REFERENCE.search(text)
    )
    scoped_count = intent == "result_status_count"
    if not (structured_followup or scoped_count) and not _config_enabled("AMS_SIMILAR_TICKETS_ENABLED"):
        return _reply("Similar-ticket tools are disabled.", draft, success=False)
    email, role, tickets = await load_verified_ticket_scope(
        ams, username, require_customer_opt_in=not (structured_followup or scoped_count),
    )
    if role == "restricted" or (role == "customer" and intent in {"experts", "recurrence", "clusters", "stats", "compare_groups", "assigned_followup", "assignment_rank", "assignment_rank_followup"}):
        return _reply("This ticket insight is restricted for your AMS account.", draft, success=False)
    if intent == "clusters" and role != "lead":
        return _reply("Recurring issue clusters require an AMS module lead.", draft, success=False)
    tickets = list({_key(row): row for row in tickets if _key(row)}.values())
    key = (email, session_id or "")
    state = _context(key)
    if scoped_count:
        previous = previous_result_scope(email, session_id, tickets)
        if previous is None:
            return _reply("Which ticket results should I use? Run a search or identify the ticket set.", draft)
        status = normalize_ticket_status(_RESULT_STATUS_COUNT.fullmatch(text.strip().strip('"“”').strip())[1])
        selected = [row for row in previous if (_status(row) in _OPEN_STATUSES if status == "open" else _status(row) == status)]
        remember_query_results(email, session_id, selected)
        return _reply(f"**{len(selected)} of {len(previous)}** accessible tickets from your last results are {status.replace('_', ' ')}.", draft, selected)
    if structured_followup and state and state.ambiguous:
        return _reply("The last answer used more than one ticket set. Which set should I use?", draft)
    if structured_followup and (not state or not state.result_ids):
        return _reply("Your last query returned no matching tickets.", draft, [])
    if intent == "resolution_followup":
        if not state or not state.result_ids:
            return _reply("Run a ticket search first so I know which tickets to check.", draft)
        selected = previous_result_scope(email, session_id, tickets)
        checked = selected[:10] if state.structured else selected
        response = await _compare(ams, checked, draft, include_workflow=role != "customer")
        documented = sum(bool(row.get("resolution")) for row in response.data or [])
        coverage = f"{len(checked)} of {len(selected)} accessible" if len(checked) < len(selected) else str(len(checked))
        response.response = (
            f"Checked {coverage} tickets from your last results. "
            f"{documented} have a documented resolution in the available AMS evidence.\n\n"
            + response.response
        )
        return response
    if intent == "all_clients_followup":
        if not state:
            return _reply("Run a ticket search first so I know which issue to search across clients.", draft)
        if role == "customer":
            return _reply("Your account can search only your AMS organization.", draft, success=False)
        if state.structured:
            return _reply("To rerun the ticket search across clients, include the filters to keep, such as the date range.", draft)
        topic = state.topic
        scoped = tickets
        if state.status:
            scoped = [row for row in tickets if _status(row) in _OPEN_STATUSES] if state.status == "open" else [row for row in tickets if _status(row) == state.status]
        ranked = await _rank_available(topic, scoped, _SEARCH_CAP)
        _remember(key, topic, ranked, None, state.status)
        details = await _details(ams) if ranked else []
        records = [_project_ticket(row, details) for row in ranked]
        return _reply(
            f"Found {len(records)} ranked matches across accessible clients"
            + (f", keeping the {state.status} status filter" if state.status else "")
            + ".\n\n" + (_render(records) if records else _NO_MATCH), draft, records,
        )
    if intent in {"assignment_rank", "assignment_rank_followup"}:
        return await _assignment_ranking(
            ams, text, tickets, state, key, draft, followup=intent == "assignment_rank_followup",
        )
    if intent == "assigned_followup":
        if not state or not state.result_ids:
            return _reply("Run a ticket search first, then ask which results have assigned consultants.", draft)
        current = {_key(row): row for row in tickets}
        details = await _details(ams)
        records = [
            _project_ticket(current[ref], details)
            for ref in state.result_ids if ref in current
        ]
        if _WHO_ASSIGNED.fullmatch(text.strip()) and state.structured:
            by_consultant = {}
            for row in records:
                if name := row["assignee"]:
                    label, refs = by_consultant.setdefault(name.casefold(), (name, []))
                    refs.append(_markdown(row["ticketNo"]))
            lines = [f"Checked consultant assignments for **{len(records)}** accessible tickets from your last results."]
            for label, refs in by_consultant.values():
                lines.append(f"- **{_markdown(label)}** — {', '.join(refs)}")
            unknown = sum(not row["assignee"] for row in records)
            if unknown:
                refs = ", ".join(_markdown(row["ticketNo"]) for row in records if not row["assignee"])
                lines.append(f"**No confirmed assignee ({unknown})** — {refs}")
            if details is None:
                lines.append("AMS assignment details are temporarily unavailable. Only direct assignments could be checked.")
            return _reply("\n\n".join(lines), draft, records)
        assigned = [row for row in records if row["assignee"] or row["assignment_note"] == "Assignment recorded, but assignee name not available"]
        if not assigned:
            message = "AMS did not return a confirmed assignment for the available results."
            if details is None:
                message = "AMS ticket details are temporarily unavailable, so assignment could not be fully checked."
            return _reply(message, draft, [])
        _remember(key, state.topic, [current[_key(row)] for row in assigned], state.client, state.status,
                  structured=state.structured)
        return _reply(_render(assigned), draft, assigned)

    if intent == "compare_tickets":
        ids = list(dict.fromkeys(ref.upper() for ref in _ID.findall(text)))
        if len(ids) != 2:
            return _reply("Please provide two ticket IDs to compare.", draft)
        selected = [next((row for row in tickets if ref in _ticket_keys(row)), None) for ref in ids]
        if any(row is None for row in selected):
            return _reply("One or both tickets are unavailable in your AMS ticket list.", draft, success=False)
        return await _compare(ams, selected, draft, include_workflow=role != "customer")
    if intent == "stats":
        return await _stats(ams, text, tickets, draft)
    if intent == "clusters":
        return await asyncio.to_thread(_clusters, _structured_rows(text, tickets), draft)

    topic = _topic(text, state)
    client_filter = None
    status_filter = None
    filtered_previous = None
    if intent == "followup":
        follow = _FOLLOWUP.fullmatch(text.strip())
        if not state:
            return _reply("Run a ticket search first so I know which results you mean.", draft)
        ordinal, status, client = follow.groups()
        if ordinal:
            position = int(ordinal) if ordinal.isdecimal() else ("first", "second", "third", "fourth", "fifth").index(ordinal.lower()) + 1
            if not 0 < position <= len(state.result_ids):
                return _reply(f"Your last search returned {len(state.result_ids)} results. There is no result at position {position}.", draft)
            row = next((row for row in tickets if _key(row) == state.result_ids[position - 1]), None)
            return await _compare(ams, [row], draft, include_workflow=role != "customer") if row else _reply("That result is no longer available in your AMS ticket list.", draft)
        if state.structured:
            if client:
                return _reply("To repeat a filtered ticket query for another client, include its filters and the client name.", draft)
            requested = normalize_ticket_status(status)
            previous = previous_result_scope(email, session_id, tickets)
            selected = [
                row for row in previous
                if (_status(row) in _OPEN_STATUSES if requested == "open" else _status(row) == requested)
            ]
            remember_query_results(email, session_id, selected)
            return _reply(f"**{len(selected)}** {requested} tickets from your last results.", draft, selected)
        topic = state.topic
        client_filter, status_filter = state.client, state.status
        if client:
            matching = _client_matches(client, tickets)
            if len(matching) != 1:
                return _reply("That client could not be identified in your available AMS tickets.", draft)
            client_filter = matching[0]
        if status:
            status_filter = status.lower()
    elif intent in {"recurrence", "experts"} and state:
        client_filter, status_filter = state.client, state.status
        tickets = [row for row in tickets if _key(row) in state.result_ids]
        filtered_previous = tickets
    elif intent == "similar":
        clients = _client_matches(text, tickets)
        if len(clients) == 1 and re.search(r"\b(?:for|from|at)\s+" + re.escape(clients[0]) + r"\b", text, re.I):
            client_filter = clients[0]
    if client_filter:
        tickets = [row for row in tickets if _value(row, "clientName") == client_filter]
    if status_filter:
        if status_filter == "open":
            tickets = [row for row in tickets if _status(row) in _OPEN_STATUSES]
        else:
            tickets = [row for row in tickets if _status(row) == status_filter]
    if intent == "followup" and status and not client:
        current = {_key(row): row for row in tickets}
        filtered_previous = [current[ref] for ref in state.result_ids if ref in current]
        if not filtered_previous:
            return _reply(f"No {status_filter} tickets were found in your last search results.", draft, [])
    if not topic:
        return _reply("What symptom or SAP error code should I look for?", draft)

    if intent == "compare_groups":
        years = list(dict.fromkeys(_YEAR.findall(text)))
        clients = _client_matches(text.split(":", 1)[0], tickets)
        if len(years) >= 2:
            groups = [(year, [row for row in tickets if _year(row) == year]) for year in years[:5]]
        elif len(clients) >= 2:
            groups = [(client, [row for row in tickets if _value(row, "clientName") == client]) for client in clients[:5]]
        else:
            return _reply("Name at least two accessible clients or two years to compare.", draft)
        results = await asyncio.gather(*(_rank_available(topic, group, 5) for _, group in groups))
        lines = ["### Comparable cases by group"]
        all_rows = []
        for (name, _), rows in zip(groups, results):
            lines.extend(["", f"**{_markdown(name)}**"])
            if not rows:
                lines.append(_NO_MATCH)
            workflow = await asyncio.gather(*(_workflow(ams, row) for row in rows))
            for row, steps in zip(rows, workflow):
                evidence = _evidence(row, steps)
                all_rows.append(row)
                lines.append(f"- **{_markdown(_key(row))}**: {_markdown(evidence['problem'] or 'Problem not recorded')}. "
                             f"Resolution: {_markdown(evidence['resolution'] or 'Not recorded')}.")
                if evidence["closing_note"]:
                    lines.append(f"  - Closing note: {_markdown(evidence['closing_note'])}")
        _remember(key, topic, all_rows)
        return _reply("\n".join(lines), draft, [_project_ticket(row, []) for row in all_rows])

    limit = _SEARCH_CAP if intent in {"experts", "recurrence"} or is_broad_similarity_request(text) else 5
    ranked = filtered_previous if filtered_previous is not None else await _rank_available(topic, tickets, limit)
    if not ranked:
        _remember(key, topic, [], client_filter, status_filter)
        return _reply(_NO_MATCH, draft, [])
    _remember(key, topic, ranked, client_filter, status_filter)
    if intent == "recurrence":
        return _recurrence(ranked, draft)
    if intent == "experts":
        return await _experts(ams, ranked, draft)
    details = await _details(ams) if role != "customer" else []
    records = [_project_ticket(row, details) for row in ranked]
    if role == "customer":
        for record in records:
            record["assignee"] = None
            record["assignment_note"] = "Consultant details restricted"
    response = _render(records)
    if _config_enabled("AMS_RAG_LLM_ANSWERS_ENABLED"):
        from services.ticket_evidence_answer import answer_ticket_evidence
        summary = await answer_ticket_evidence(text, records, details)
        if summary:
            response = summary
    if limit == _SEARCH_CAP:
        response += f"\n\nShowing {len(records)} ranked matches from the searchable AMS records (limit {limit})."
    return _reply(response, draft, records)


_duplicate_acknowledgements: OrderedDict[tuple[str, str], tuple[str, float]] = OrderedDict()


async def duplicate_ticket_warning(ams, username, session_id, draft):
    """Return a single warning for an unchanged draft before its next explicit approval."""
    if not _config_enabled("AMS_RAG_DUPLICATE_CHECK_ENABLED"):
        return None
    topic = _description(draft)
    client = _value(draft, "clientName")
    if not topic or not client:
        return None
    token_digest = hashlib.sha256((ams.token or "").encode()).hexdigest()
    key = (token_digest, session_id or "")
    fingerprint = hashlib.sha256(json.dumps(draft, sort_keys=True, default=str).encode()).hexdigest()
    pending = _duplicate_acknowledgements.get(key)
    if pending and pending[0] == fingerprint and pending[1] > time.monotonic():
        _duplicate_acknowledgements.pop(key, None)
        return None
    _, role, tickets = await load_verified_ticket_scope(ams, username)
    if role == "restricted":
        return None
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    candidates = []
    for row in tickets:
        if (_value(row, "clientName") or "").casefold() != client.casefold():
            continue
        recorded = safe_parse_datetime(_value(row, "createddate", "reportedon", "reportedDate"))
        if _status(row) in _OPEN_STATUSES or recorded and recorded >= cutoff:
            candidates.append(row)
    matches = await asyncio.to_thread(_rank_tickets, topic, candidates, 3)
    if not matches:
        return None
    _duplicate_acknowledgements[key] = (fingerprint, time.monotonic() + 1800)
    _duplicate_acknowledgements.move_to_end(key)
    while len(_duplicate_acknowledgements) > 1000:
        _duplicate_acknowledgements.popitem(last=False)
    refs = ", ".join(f"**{_markdown(_key(row))}**" for row in matches)
    return f"These open or recent AMS tickets may overlap with your draft: {refs}. Reply **Submit** again to create a separate ticket, or **Cancel** to discard the draft."
