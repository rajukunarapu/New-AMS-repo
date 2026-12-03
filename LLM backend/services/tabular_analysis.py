"""Validated tabular operations over authorized ticket records, without generated code."""
import math
import re
import statistics
from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, model_validator

from query_engine import _OPEN_STATUSES, normalize_group_name, normalize_priority_string, normalize_ticket_status, safe_parse_datetime

def normalize_name(value):
    if not isinstance(value, str):
        return value
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", value).lower()


Name = Annotated[str, BeforeValidator(normalize_name), StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,49}$")]
FIELDS = {
    "ticket_id": ("ticketNo", "ticketId"),
    "txn_id": ("txnId",),
    "client": ("clientName",),
    "module": ("assigntogroup", "module"),
    "status": ("ticketStatus", "ticketStaus", "status"),
    "priority": ("priority",),
    "ticket_type": ("typeofticket", "typeofTicket", "typeOfTicket", "ticketType", "type"),
    "assignee": ("assignee", "assignedtoName", "assignedTo", "consultantName"),
    "reporter": ("reportedby", "createdname", "createdEmails"),
    "reporter_email": ("createdEmails", "reporterEmail"),
    "created_at": ("createddate", "reportedon"),
    "closed_at": ("closedondate", "closedDate"),
    "resolved_at": ("resolvedon", "resolvedDate", "resolvedAt"),
    "acknowledged_at": ("customerAcknowledgedOn", "acknowledgedOn"),
    "assigned_at": ("assignedOn", "assignedDate", "assignedAt"),
    "resolved_by": ("resolvedByName", "resolverName", "resolvedBy"),
    "description": ("descriptionofTicket", "description"),
    "resolution": ("resolution", "solution", "resolutionNotes", "resolutionDetails"),
    "root_cause": ("rootCause", "statedRootCause", "rca"),
    "remarks": ("remarks",),
    "approved_hours": ("approvedHours",),
    "working_days": ("workingDays",),
}
DATE_FIELDS = {"created_at", "closed_at", "resolved_at", "acknowledged_at", "assigned_at"}
ALIASES = {alias.casefold(): field for field, aliases in FIELDS.items() for alias in aliases}
ALIASES["name"] = "assignee"
FieldRef = Annotated[str, BeforeValidator(lambda value: ALIASES.get(value.casefold(), normalize_name(value))
                                        if isinstance(value, str) else value),
                     StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,49}$")]


def canonical_record(row):
    result = {}
    for field, aliases in FIELDS.items():
        result[field] = next((row[key] for key in aliases if row.get(key) not in (None, "")), None)
    if "name" in row:
        result["assignee"] = row["name"] or None
    result["status"] = normalize_ticket_status(result["status"])
    result["priority"] = normalize_priority_string(result["priority"])
    result["module"] = normalize_group_name(result["module"]) or result["module"]
    for field, value in result.items():
        if isinstance(value, (dict, list)):
            result[field] = None
    for field in ("approved_hours", "working_days"):
        if isinstance(result[field], str):
            try:
                result[field] = float(result[field])
            except ValueError:
                result[field] = None
    for field in DATE_FIELDS:
        result[field] = safe_parse_datetime(result[field])
    result["_ticket_ids"] = [str(result["ticket_id"]).upper()] if result["ticket_id"] else []
    return result


class Expression(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["field", "literal", "now", "coalesce", "add", "subtract", "multiply",
                "divide", "date_diff", "eq", "ne", "gt", "gte", "lt", "lte",
                "and", "or", "not", "contains", "in", "if", "is_missing", "date_part", "percentage"]
    field: FieldRef | None = None
    value: Any = None
    args: list["Expression"] = Field(default_factory=list, max_length=8)
    unit: Literal["days", "hours", "minutes"] = "days"
    part: Literal["year", "month", "day", "weekday", "year_month"] = "year_month"

    @model_validator(mode="after")
    def validate_shape(self):
        if (self.op == "field") != bool(self.field):
            raise ValueError("Field expressions require a field name")
        if self.op in {"field", "literal", "now"} and self.args:
            raise ValueError("This expression takes no arguments")
        if self.op != "literal" and self.value is not None:
            raise ValueError("Values belong to literal expressions")
        values = self.value if isinstance(self.value, list) else [self.value]
        if len(values) > 100 or any(type(value) not in (str, int, float, bool, type(None)) for value in values):
            raise ValueError("Literals must contain bounded scalar data")
        if any(isinstance(value, float) and not math.isfinite(value) for value in values):
            raise ValueError("Numeric literals must be finite")
        if any(type(value) in (int, float) and abs(value) > 1e15 for value in values):
            raise ValueError("Numeric literals exceed the calculation bound")
        arity = {"not": 1, "is_missing": 1, "if": 3, "date_part": 1}
        if self.op not in {"field", "literal", "now", "coalesce", "and", "or"}:
            if len(self.args) != arity.get(self.op, 2):
                raise ValueError("Incorrect expression argument count")
        if self.op in {"coalesce", "and", "or"} and len(self.args) < 2:
            raise ValueError("This expression needs at least two arguments")
        return self


class Metric(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    function: Literal["count", "count_non_null", "count_if", "distinct_count", "sum", "mean", "median", "min", "max"]
    field: FieldRef | None = None

    @model_validator(mode="after")
    def validate_field(self):
        if self.function != "count" and not self.field:
            raise ValueError("This metric requires a field")
        return self


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["derive", "filter", "aggregate", "window", "sort", "select", "limit"]
    name: Name | None = None
    expression: Expression | None = None
    group_by: list[FieldRef] = Field(default_factory=list, max_length=3)
    metrics: list[Metric] = Field(default_factory=list, max_length=8)
    fields: list[FieldRef] = Field(default_factory=list, max_length=12)
    direction: Literal["asc", "desc"] = "desc"
    count: int | None = Field(default=None, ge=1, le=100, strict=True)

    @model_validator(mode="after")
    def validate_action(self):
        if (self.type in {"derive", "filter"}) != (self.expression is not None):
            raise ValueError("Derive and filter require expressions")
        if (self.type == "derive") != bool(self.name):
            raise ValueError("Only derive declares a column")
        if (self.type in {"aggregate", "window"}) != bool(self.metrics):
            raise ValueError("Aggregate and window require metrics")
        if self.group_by and self.type not in {"aggregate", "window"}:
            raise ValueError("Grouping belongs to aggregate")
        if (self.type in {"select", "sort"}) != bool(self.fields):
            raise ValueError("Select and sort require fields")
        if (self.type == "limit") != bool(self.count):
            raise ValueError("Limit requires a count")
        return self


def expression_fields(expression, depth=0):
    if depth > 8:
        raise ValueError("Expression nesting is too deep")
    fields = {expression.field} if expression.field else set()
    for argument in expression.args:
        fields.update(expression_fields(argument, depth + 1))
    return fields


class AnalysisSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actions: list[Action] = Field(min_length=1, max_length=12)

    def required_fields(self):
        references = set()
        for action in self.actions:
            references.update(action.fields + action.group_by)
            references.update(metric.field for metric in action.metrics if metric.field)
            if action.expression:
                references.update(expression_fields(action.expression))
        return references & set(FIELDS)

    @model_validator(mode="after")
    def validate_columns(self):
        available = set(FIELDS)
        boolean_columns = set()
        percentage_columns = set()
        for action in self.actions:
            references = set(action.fields + action.group_by)
            if action.expression:
                references.update(expression_fields(action.expression))
            references.update(metric.field for metric in action.metrics if metric.field)
            if references - available:
                raise ValueError(f"Unavailable columns: {sorted(references - available)}")
            if action.type == "derive":
                if action.name in available:
                    raise ValueError("Derived columns cannot overwrite evidence")
                available.add(action.name)
                if action.expression.op in {"eq", "ne", "gt", "gte", "lt", "lte", "and", "or", "not", "contains", "in", "is_missing"}:
                    boolean_columns.add(action.name)
                def percentage_expression(expression):
                    if expression.op == "percentage":
                        return True
                    if expression.field in percentage_columns:
                        return True
                    if expression.op == "multiply" and any(
                        argument.op == "literal" and argument.value == 100 for argument in expression.args
                    ):
                        return True
                    return any(percentage_expression(argument) for argument in expression.args)
                is_percentage = percentage_expression(action.expression)
                if re.search(r"(?:^|_)(?:percentage|percent|pct)(?:_|$)", action.name) and not is_percentage:
                    raise ValueError("Percentage outputs require the percentage operator or an explicit 100 multiplier")
                if is_percentage:
                    percentage_columns.add(action.name)
            elif action.type in {"aggregate", "window"}:
                if any(metric.function == "count" and metric.field in boolean_columns for metric in action.metrics):
                    raise ValueError("Use count_if for true conditions, or count_non_null for boolean sample counts")
                names = [metric.name for metric in action.metrics]
                if len(set(names)) != len(names) or set(names) & set(FIELDS):
                    raise ValueError("Aggregate names must be distinct")
                if action.type == "window":
                    if set(names) & available:
                        raise ValueError("Window columns cannot overwrite evidence")
                    available.update(names)
                else:
                    available = set(action.group_by + names)
                    boolean_columns &= set(action.group_by)
            elif action.type == "select":
                available = set(action.fields)
                boolean_columns &= available
        return self


def _numeric(value):
    if type(value) in (int, float):
        return math.isfinite(value)
    return False


def evaluate(expression, row, now):
    if expression.op == "field":
        return row.get(expression.field)
    if expression.op == "literal":
        return expression.value
    if expression.op == "now":
        return now
    values = [evaluate(argument, row, now) for argument in expression.args]
    operation = expression.op
    if operation == "coalesce":
        return next((value for value in values if value is not None), None)
    if operation == "is_missing":
        return values[0] is None
    if operation == "if":
        return values[1] if values[0] is True else values[2] if values[0] is False else None
    if operation == "date_part":
        value = values[0]
        stamp = value if isinstance(value, datetime) else safe_parse_datetime(value) if isinstance(value, str) else None
        if stamp is None:
            return None
        return stamp.strftime("%Y-%m") if expression.part == "year_month" else (
            stamp.weekday() if expression.part == "weekday" else getattr(stamp, expression.part)
        )
    if operation in {"and", "or", "not"}:
        if any(value is not None and not isinstance(value, bool) for value in values):
            return None
        if operation == "not":
            return None if values[0] is None else not values[0]
        if operation == "and":
            return False if False in values else None if None in values else True
        return True if True in values else None if None in values else False
    if any(value is None for value in values):
        return None
    left, right = values
    if operation in {"eq", "ne", "gt", "gte", "lt", "lte"}:
        if isinstance(left, datetime) and not isinstance(right, datetime):
            right = safe_parse_datetime(right)
        elif isinstance(right, datetime) and not isinstance(left, datetime):
            left = safe_parse_datetime(left)
        if left is None or right is None:
            return None
    if operation == "date_diff":
        end = left if isinstance(left, datetime) else safe_parse_datetime(left) if isinstance(left, str) else None
        start = right if isinstance(right, datetime) else safe_parse_datetime(right) if isinstance(right, str) else None
        if end is None or start is None or end < start:
            return None
        seconds = (end - start).total_seconds()
        return seconds / {"days": 86400, "hours": 3600, "minutes": 60}[expression.unit]
    if operation in {"add", "subtract", "multiply", "divide", "percentage"}:
        if not all(_numeric(value) for value in values):
            return None
        if operation in {"divide", "percentage"} and right == 0:
            return None
        result = {"add": lambda: left + right, "subtract": lambda: left - right,
                  "multiply": lambda: left * right, "divide": lambda: left / right,
                  "percentage": lambda: 100 * left / right}[operation]()
        return result if math.isfinite(result) else None
    if operation in {"eq", "ne"}:
        for index, argument in enumerate(expression.args):
            other = expression.args[1 - index]
            if argument.op == "field" and other.op == "literal":
                value, target = values[index], values[1 - index]
                if argument.field == "status":
                    target = normalize_ticket_status(target)
                    equal = value in _OPEN_STATUSES if target == "open" else value == target
                    return equal if operation == "eq" else not equal
                if argument.field == "priority":
                    target = normalize_priority_string(target)
                    if target is None:
                        return None
                    return (value == target) if operation == "eq" else (value != target)
        equal = str(left).casefold() == str(right).casefold() if isinstance(left, str) and isinstance(right, str) else left == right
        return equal if operation == "eq" else not equal
    if operation == "contains":
        return str(right).casefold() in str(left).casefold()
    if operation == "in":
        if not isinstance(right, list):
            return None
        return left.casefold() in [str(value).casefold() for value in right] if isinstance(left, str) else left in right
    try:
        return {"gt": lambda: left > right, "gte": lambda: left >= right,
                "lt": lambda: left < right, "lte": lambda: left <= right}[operation]()
    except TypeError:
        return None


def profile_records(tickets):
    rows = [canonical_record(row) for row in tickets]
    return {"ticket_count": len(rows), "populated_fields": {
        field: sum(row[field] is not None for row in rows) for field in FIELDS
    }, "workflow_inspection_limit": 5}


def run_analysis(spec, tickets, now=None):
    spec = AnalysisSpec.model_validate(spec)
    now = now or datetime.now(timezone.utc)
    rows = [canonical_record(row) for row in tickets]
    coverage = []
    calculations = []
    for action in spec.actions:
        if action.type == "derive":
            for row in rows:
                value = evaluate(action.expression, row, now)
                row[action.name] = value if value is None or isinstance(value, (str, int, float, bool, datetime)) else None
            valid = sum(row[action.name] is not None for row in rows)
            coverage.append({"field": action.name, "available": valid, "missing": len(rows) - valid})
            calculations.append(action.model_dump(mode="json", exclude_none=True))
        elif action.type == "filter":
            predicates = [(row, evaluate(action.expression, row, now)) for row in rows]
            coverage.append({"filter_input": len(rows), "unknown_predicates": sum(value is None for _, value in predicates)})
            rows = [row for row, value in predicates if value is True]
        elif action.type in {"aggregate", "window"}:
            groups = {}
            for row in rows:
                key = tuple(row[field].casefold() if isinstance(row[field], str) else row[field] for field in action.group_by)
                groups.setdefault(key, []).append(row)
            if not rows and not action.group_by:
                groups[()] = []
            output = []
            for key, members in groups.items():
                labels = {field: members[0][field] for field in action.group_by}
                record = dict(labels)
                record["_ticket_ids"] = sorted({ref for row in members for ref in row["_ticket_ids"]})
                for metric in action.metrics:
                    candidates = [row.get(metric.field) for row in members] if metric.field else [1] * len(members)
                    values = [value for value in candidates if value is not None]
                    if metric.function in {"sum", "mean", "median"}:
                        values = [value for value in values if _numeric(value)]
                    elif metric.function in {"min", "max"}:
                        numeric = [value for value in values if _numeric(value)]
                        values = numeric or [value for value in values if isinstance(value, datetime)]
                    if metric.function in {"count", "count_non_null"}:
                        value = len(values)
                    elif metric.function == "count_if":
                        values = [value for value in values if isinstance(value, bool)]
                        value = sum(value is True for value in values)
                    elif metric.function == "distinct_count":
                        value = len(set(values))
                    elif not values:
                        value = None
                    else:
                        value = {"sum": sum, "mean": statistics.mean, "median": statistics.median,
                                 "min": min, "max": max}[metric.function](values)
                    record[metric.name] = value
                    coverage.append({"metric": metric.name, "group": labels,
                                     "available": len(values), "missing": len(members) - len(values)})
                if action.type == "window":
                    measurements = {metric.name: record[metric.name] for metric in action.metrics}
                    output.extend({**row, **measurements} for row in members)
                else:
                    output.append(record)
            rows = output
        elif action.type == "sort":
            for field in reversed(action.fields):
                present = [row for row in rows if row.get(field) is not None]
                absent = [row for row in rows if row.get(field) is None]
                present.sort(key=lambda row: (0, row[field]) if _numeric(row[field]) else (1, str(row[field]).casefold()),
                             reverse=action.direction == "desc")
                rows = present + absent
        elif action.type == "select":
            rows = [{**{field: row.get(field) for field in action.fields}, "_ticket_ids": row["_ticket_ids"]} for row in rows]
        else:
            rows = rows[:action.count]
    references = sorted({ref for row in rows for ref in row["_ticket_ids"]})
    total_rows = len(rows)
    visible = []
    for row in rows[:20]:
        visible.append({
            key: value.isoformat() if isinstance(value, datetime) else round(value, 4) if isinstance(value, float) else value
            for key, value in row.items() if key != "_ticket_ids"
        })
    return {"rows": visible, "result_rows": total_rows, "ticket_ids": references, "input_tickets": len(tickets),
            "coverage": coverage[:100], "coverage_entries": len(coverage), "calculations": calculations}
