"""Provider-reported token accounting without logging prompt or answer contents."""
import json
import logging
from contextvars import ContextVar


feature = ContextVar("llm_feature", default="unspecified")
call_id = ContextVar("llm_call_id", default=None)
logger = logging.getLogger("LLM_USAGE")


def record_usage(model, provider, prompt, system, usage, status, elapsed_ms):
    """Unknown usage stays null; estimates are never presented as billed tokens."""
    try:
        usage = usage if isinstance(usage, dict) else {}
        event = {
            "event": "llm_usage", "feature": feature.get(), "call_id": call_id.get(), "model": model,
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
        logger.info(json.dumps(event, separators=(",", ":")))
    except Exception:
        # Accounting must never prevent a valid answer from being returned.
        logger.warning("LLM usage metadata could not be recorded.")


def record_validation(model, accepted):
    logger.info(json.dumps({"event": "llm_validation", "call_id": call_id.get(),
                            "feature": feature.get(), "model": model,
                            "accepted": bool(accepted)}, separators=(",", ":")))
