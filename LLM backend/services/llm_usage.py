"""Provider-reported token accounting without logging prompt or answer contents."""
import json
import logging
from contextvars import ContextVar
from datetime import datetime
from typing import Any, Dict, List, Optional, Union


feature = ContextVar("llm_feature", default="unspecified")
call_id = ContextVar("llm_call_id", default=None)
request_events: ContextVar[Optional[List[Dict[str, Any]]]] = ContextVar("llm_request_events", default=None)
request_started_at: ContextVar[Optional[str]] = ContextVar("llm_request_started_at", default=None)
logger = logging.getLogger("LLM_USAGE")


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _sum_numeric(events: List[Dict[str, Any]], key: str) -> Optional[Union[int, float]]:
    if not events:
        return 0
    values = [e[key] for e in events if isinstance(e.get(key), (int, float))]
    if not values:
        return None
    total = sum(values)
    return round(total, 8) if isinstance(total, float) else total


def start_request_usage(started_at: Optional[str] = None):
    """Start collecting LLM usage events for the current async request."""
    events_token = request_events.set([])
    ts_token = request_started_at.set(started_at or _now_iso())
    return (events_token, ts_token)


def finish_request_usage(
    token,
    *,
    request_id: str,
    action_type: Optional[str] = None,
    success: Optional[bool] = None,
    elapsed_ms: Optional[float] = None,
) -> None:
    """Log aggregated input/output token totals for the current request and reset context."""
    events = request_events.get() or []
    started_ts = request_started_at.get()
    if isinstance(token, tuple):
        events_token, ts_token = token
        request_events.reset(events_token)
        request_started_at.reset(ts_token)
    else:
        request_events.reset(token)
    try:
        summary = {
            "event": "chat_request_tokens",
            "timestamp": started_ts or _now_iso(),
            "completed_at": _now_iso(),
            "request_id": request_id,
            "action_type": action_type,
            "success": success,
            "llm_calls": len(events),
            "input_tokens": _sum_numeric(events, "input_tokens"),
            "output_tokens": _sum_numeric(events, "output_tokens"),
            "total_tokens": _sum_numeric(events, "total_tokens"),
            "cached_input_tokens": _sum_numeric(events, "cached_input_tokens"),
            "reasoning_tokens": _sum_numeric(events, "reasoning_tokens"),
            "cost": _sum_numeric(events, "cost"),
            "elapsed_ms": round(elapsed_ms) if elapsed_ms is not None else None,
            "calls": [
                {
                    "timestamp": e.get("timestamp"),
                    "feature": e.get("feature"),
                    "model": e.get("model"),
                    "status": e.get("status"),
                    "input_tokens": e.get("input_tokens"),
                    "output_tokens": e.get("output_tokens"),
                    "total_tokens": e.get("total_tokens"),
                    "elapsed_ms": e.get("elapsed_ms"),
                }
                for e in events
            ],
        }
        logger.info(json.dumps(summary, separators=(",", ":")))
    except Exception:
        logger.warning("LLM request token summary could not be recorded.")


def record_usage(model, provider, prompt, system, usage, status, elapsed_ms):
    """Unknown usage stays null; estimates are never presented as billed tokens."""
    try:
        usage = usage if isinstance(usage, dict) else {}
        event = {
            "event": "llm_usage", "timestamp": _now_iso(), "feature": feature.get(), "call_id": call_id.get(), "model": model,
            "provider": provider, "status": status, "elapsed_ms": round(elapsed_ms),
            "input_chars": len(prompt or "") + len(system or ""),
            "input_tokens": usage.get("prompt_tokens", usage.get("prompt_token_count")),
            "output_tokens": usage.get("completion_tokens", usage.get("candidates_token_count")),
            "total_tokens": usage.get("total_tokens", usage.get("total_token_count")),
            "cached_input_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens",
                                    usage.get("cached_content_token_count")),
            "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens",
                                  usage.get("thoughts_token_count")),
            "cost": usage.get("cost"),
        }
        active_events = request_events.get()
        if active_events is not None:
            active_events.append(event)
        logger.info(json.dumps(event, separators=(",", ":")))
    except Exception:
        # Accounting must never prevent a valid answer from being returned.
        logger.warning("LLM usage metadata could not be recorded.")


def record_validation(model, accepted):
    logger.info(json.dumps({"event": "llm_validation", "call_id": call_id.get(),
                            "feature": feature.get(), "model": model,
                            "accepted": bool(accepted)}, separators=(",", ":")))
