"""Small model-facing scope descriptions; execution retains the full backend sets."""
import copy
import json


def compact_conversation_result(result):
    if result is None:
        return None
    context = {key: copy.deepcopy(value) for key, value in result.items()
               if key not in {"ticket_ids", "named_sets"}}
    ids = result.get("ticket_ids") or []
    sets = result.get("named_sets") or {}
    context.update(
        ticket_ids=list(ids[:5]),
        ticket_count=len(ids),
        named_sets={name: list(members[:3]) for name, members in sets.items()},
        named_set_counts={name: len(members) for name, members in sets.items()},
        ticket_ids_are_previews=True,
    )
    return context


def compact_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
