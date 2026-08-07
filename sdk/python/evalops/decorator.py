"""The @trace decorator: instruments a function to capture and submit an
EvalOps trace on every call."""
import functools
import inspect
import time

from evalops.client import EvalOpsClient, get_default_client

# Tried in order when prompt_arg/context_arg aren't explicitly given, since we
# can't know an arbitrary wrapped function's parameter names ahead of time.
COMMON_PROMPT_ARG_NAMES = ("prompt", "question", "query", "input", "user_input")
COMMON_CONTEXT_ARG_NAMES = ("context", "contexts", "retrieved_context", "docs")


def _extract_arg(bound_args: dict, candidates: tuple, explicit: str | None):
    if explicit:
        return bound_args.get(explicit)
    for name in candidates:
        if name in bound_args:
            return bound_args[name]
    return None


def _coerce_response_text(value) -> str:
    """Best-effort extraction of response text from common LLM client return
    shapes (OpenAI/Groq-style objects, dicts, or plain strings)."""
    if isinstance(value, str):
        return value
    for attr_path in ("choices.0.message.content", "content", "text"):
        try:
            obj = value
            for part in attr_path.split("."):
                obj = obj[int(part)] if part.isdigit() else getattr(obj, part)
            if isinstance(obj, str):
                return obj
        except (AttributeError, IndexError, KeyError, TypeError):
            continue
    return str(value)


def trace(
    project: str,
    *,
    model: str | None = None,
    prompt_arg: str | None = None,
    context_arg: str | None = None,
    session_id: str | None = None,
    client: EvalOpsClient | None = None,
):
    """Decorator that captures a function's call as an EvalOps trace (prompt,
    context, response, latency, model) and submits it for scoring.

    Works on both sync and async functions. Trace submission runs in a
    background thread by default and never raises into your application.

    Usage:
        @trace(project="my-rag-app")
        def ask_llm(question, context):
            return call_llm(question, context)

        # If your function's args don't match common names (prompt/question/
        # query, context/contexts/docs), point at them explicitly:
        @trace(project="my-rag-app", prompt_arg="user_msg", context_arg="docs_used")
        def ask_llm(user_msg, docs_used):
            ...
    """

    def decorator(fn):
        is_async = inspect.iscoroutinefunction(fn)
        sig = inspect.signature(fn)
        _client = client or get_default_client()

        def _build_payload(bound_args: dict, result, latency_ms: int) -> dict:
            prompt = _extract_arg(bound_args, COMMON_PROMPT_ARG_NAMES, prompt_arg)
            context = _extract_arg(bound_args, COMMON_CONTEXT_ARG_NAMES, context_arg)
            if context is not None and not isinstance(context, list):
                context = [str(context)]

            resolved_session_id = session_id or bound_args.get("session_id")
            resolved_model = model or getattr(result, "model", None) or "unknown"

            return {
                "project": project,
                "prompt": str(prompt) if prompt is not None else "",
                "context": context,
                "response": _coerce_response_text(result),
                "model": resolved_model,
                "session_id": resolved_session_id,
                "latency_ms": latency_ms,
            }

        if is_async:

            @functools.wraps(fn)
            async def async_wrapper(*args, **kwargs):
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                start = time.perf_counter()
                result = await fn(*args, **kwargs)
                latency_ms = int((time.perf_counter() - start) * 1000)
                _client.send_trace(_build_payload(bound.arguments, result, latency_ms))
                return result

            return async_wrapper
        else:

            @functools.wraps(fn)
            def sync_wrapper(*args, **kwargs):
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                start = time.perf_counter()
                result = fn(*args, **kwargs)
                latency_ms = int((time.perf_counter() - start) * 1000)
                _client.send_trace(_build_payload(bound.arguments, result, latency_ms))
                return result

            return sync_wrapper

    return decorator