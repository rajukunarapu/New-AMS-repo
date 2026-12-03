"""Consistent ticket presentation contracts, independent of model phrasing."""
import copy
import re
from collections import Counter


def requested_presentation(message):
    text = str(message or "").strip()
    if re.search(r"\b(?:create|raise|submit|log)\s+(?:a\s+)?(?:new\s+)?ticket\b", text, re.I):
        return None
    target = re.search(r"\btickets?\b|\b[A-Z]{2,8}[-_]?[0-9]{4,12}\b|\b(?:these|those|them)\b", text, re.I)
    if not target:
        return None
    if re.search(r"\bsummari[sz](?:e|ation)|\bsummary\b|\boverview\b", text, re.I):
        return "summarize"
    if re.search(r"\bdetails?\b|\bfull\s+(?:ticket\s+)?information\b", text, re.I):
        return "details"
    if re.fullmatch(r"(?:please\s+)?(?:show|get|fetch|view|display)(?:\s+me)?\s+(?:ticket\s+)?[A-Z]{2,8}[-_]?[0-9]{4,12}[?.!\s]*", text, re.I):
        return "details"
    return None


def enforce_presentation(plan, mode, message=None):
    """Change presentation only; preserve population, dependencies and evidence tools."""
    if not isinstance(plan, dict):
        return plan
    result = copy.deepcopy(plan)
    references = set(re.findall(r"\b[A-Z]{2,8}[-_]?[0-9]{4,12}\b", message or "", re.I))
    exact = next(iter(references)).upper() if len(references) == 1 and not re.search(
        r"\b(?:compare|versus|vs|similar|related|except|excluding|other|like)\b", message or "", re.I,
    ) else None
    for step in result.get("steps", []):
        aliases = {"ticket_details": "details", "detail": "details", "summary": "summarize", "summarization": "summarize"}
        step["operation"] = aliases.get(step.get("operation"), step.get("operation"))
        if mode and step.get("operation") in {"list", "records", "details", "summarize"}:
            # Assignee inspection has a separate verified-assignment lookup.
            if step.get("field") == "assignee":
                continue
            step["operation"] = mode
            step.pop("field", None)
            if exact and not step.get("source"):
                # An explicit reference is authoritative; a model must not widen
                # a single-ticket presentation into an unfiltered population.
                for field in ("ticket_no", "client", "status", "priority", "group", "group_or_module",
                              "topic", "start", "end", "ticket_type", "reporter", "assignee", "previous_set"):
                    step.pop(field, None)
                step.update(ticket=exact, scope="available")
    steps = result.get("steps", [])
    if mode == "summarize" and steps and steps[-1].get("operation") != "summarize" and len(steps) < 6:
        sources = [index for index, step in enumerate(steps, 1)
                   if step.get("operation") in {"list", "details", "records", "assignments", "analyze", "workflow"}]
        if sources:
            steps.append({"operation": "summarize", "source": sources[-1]})
    return result


def summarize_tickets(rows, plain):
    """Summarize the actual selected records with no additional model call."""
    if not rows:
        return "No matching tickets are available to summarize."
    if len(rows) == 1:
        row = rows[0]
        lines = [f"**Ticket summary — {plain(row.get('ticketNo') or row.get('ticketId') or 'Unknown reference')}**"]
        def fact(label, aliases, limit=240):
            value = next((row[key] for key in aliases if row.get(key) not in (None, "")), None)
            if value is None:
                return None
            text = str(value)
            return f"{label}: {plain(text[:limit])}" + ("… (excerpt)" if len(text) > limit else "")

        description = fact("Reported issue", ("descriptionofTicket", "description"))
        lines.append(description or "No description is recorded.")
        context = [fact("Client", ("clientName",)), fact("Status", ("ticketStatus", "status")),
                   fact("Priority", ("priority",)), fact("Assignment group", ("assigntogroup", "module"))]
        lines.append("; ".join(item for item in context if item))
        reported = [fact("Reported by", ("reportedby", "createdname")),
                    fact("Reported", ("reportedon", "createddate")), fact("Closed", ("closedondate", "closedDate"))]
        lines.append("; ".join(item for item in reported if item))
        evidence = [fact("Recorded resolution", ("resolution", "solution", "resolutionNotes", "resolutionDetails")),
                    fact("Recorded root cause", ("rootCause", "statedRootCause", "rca")), fact("Remarks", ("remarks",))]
        lines.append("; ".join(item for item in evidence if item))
        if not any(row.get(key) for key in ("resolution", "solution", "resolutionNotes", "resolutionDetails")):
            lines.append("No explicit resolution is recorded in the available ticket fields.")
        return "\n\n".join(line for line in lines if line)
    lines = [f"**Ticket summary — {len(rows)} matching tickets**"]
    for label, aliases in [("Status", ("ticketStatus", "status")), ("Priority", ("priority",)),
                           ("Client", ("clientName",)), ("Assignment group", ("assigntogroup", "module"))]:
        counts = Counter(str(next((row[key] for key in aliases if row.get(key) not in (None, "")), "Not recorded")) for row in rows)
        ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        lines.append(f"- {label}: " + "; ".join(f"{plain(value)}: {count}" for value, count in ordered[:10]))
        if len(ordered) > 10:
            lines.append(f"  Showing 10 of {len(ordered)} {label.lower()} categories; totals use the full selected set.")
    described = sum(bool(row.get("descriptionofTicket") or row.get("description")) for row in rows)
    resolved = sum(any(row.get(key) for key in ("resolution", "solution", "resolutionNotes", "resolutionDetails")) for row in rows)
    lines.extend([f"- Descriptions available: {described} of {len(rows)}.",
                  f"- Explicit resolution text available: {resolved} of {len(rows)}.",
                  "**Description examples** (up to 5; not a recurring-issue analysis):"])
    for row in rows[:5]:
        text = str(row.get("descriptionofTicket") or row.get("description") or "No description recorded")
        lines.append(f"- **{plain(row.get('ticketNo') or row.get('ticketId') or 'Unknown reference')}** — {plain(text[:250])}" +
                     ("… (see full ticket details)" if len(text) > 250 else ""))
    return "\n".join(lines)
