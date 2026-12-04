"""The provider may select a supported evidence ID. Its text never reaches a report or dispatcher."""

import asyncio
import json
import time

from .gateway import ModelReply, ModelRequest, is_rate_limit
from .schemas import Status, TaskError, strict_json


class MockGateway:
    def __init__(self):
        self.requests = []

    async def complete(self, request):
        self.requests.append(request)
        options = request.schema["properties"]["priority"]["enum"]
        return ModelReply(json.dumps({"priority": options[0]}), 24, 8)


async def bounded(awaitable, budget, seconds):
    task = asyncio.ensure_future(awaitable)
    stop = time.monotonic() + seconds
    try:
        while not task.done():
            budget.check()
            remaining = min(stop, budget.until) - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            await asyncio.wait({task}, timeout=min(0.05, remaining))
        budget.check()
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            # Retrieve a late failure without holding the caller hostage to a misbehaving adapter.
            task.add_done_callback(lambda t: None if t.cancelled() else t.exception())


async def consult(gateway, req, ctx, budget, usage, issues):
    # External data, filenames, query, task id, review prose and secret values never enter a prompt.
    choices = list(dict.fromkeys(i["rule"] for i in issues)) or ["NO_FINDINGS"]
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["priority"],
        "properties": {"priority": {"type": "string", "enum": choices}},
    }
    function = {
        "type": "function",
        "function": {
            "name": "prioritize",
            "parameters": schema,
            "description": "Select a defensive review category.",
        },
    }
    depth = getattr(ctx, "reasoning_depth", "standard")
    if depth not in {"brief", "standard", "thorough"}:
        raise ValueError("Invalid reasoning depth.")
    tokens = min(req.max_output_tokens, {"brief": 48, "standard": 96, "thorough": 192}[depth])
    if tokens < 8 or req.max_model_calls < 1 or gateway is None:
        raise TaskError(
            "model_unavailable",
            "Model or model budget unavailable; local findings are retained.",
            Status.PARTIAL,
        )
    messages = [
        {
            "role": "system",
            "content": "Select one remediation category from the provided evidence. Return only the declared structured answer.",
        },
        {
            "role": "user",
            "content": json.dumps(
                [{"rule": rule, "count": sum(i["rule"] == rule for i in issues)} for rule in choices]
            ),
        },
    ]
    request = ModelRequest(messages, schema, tokens, getattr(ctx, "model", None), (function,))
    attempts = min(req.max_model_calls, 1 + min(2, max(0, getattr(ctx, "retry_limit", 1))))
    for attempt in range(attempts):
        usage["model_calls"] += 1
        try:
            reply = await bounded(
                gateway.complete(request), budget, min(30, getattr(ctx, "model_timeout", 15))
            )
        except TaskError:
            raise
        except Exception as err:
            if is_rate_limit(err) and attempt + 1 < attempts:
                await bounded(asyncio.sleep(min(2, max(0, float(err.retry_after)))), budget, 3)
                continue
            raise TaskError(
                "provider_unavailable", "Model provider unavailable or timed out.", Status.PARTIAL
            ) from None
        for field in ("input_tokens", "output_tokens"):
            n = getattr(reply, field, None)
            if type(n) is int and n >= 0:
                usage[field] += n
        if all(type(getattr(reply, k, None)) is int for k in ("input_tokens", "output_tokens")):
            usage["usage_reported_calls"] += 1
        else:
            usage["unreported_output_reserved"] = tokens
        if usage["output_tokens"] > req.max_output_tokens:
            raise TaskError(
                "model_budget", "Provider exceeded its requested output budget.", Status.PARTIAL
            )
        try:
            calls = getattr(reply, "tool_calls", []) or []
            if calls:
                if len(calls) != 1 or calls[0]["function"]["name"] != "prioritize":
                    raise ValueError
                raw = calls[0]["function"]["arguments"]
            else:
                raw = reply.content
            if isinstance(raw, str) and len(raw) <= 4096:
                raw = strict_json(raw)
            if type(raw) is not dict or set(raw) != {"priority"} or raw["priority"] not in choices:
                raise ValueError
            return raw["priority"]
        except (KeyError, TypeError, IndexError, ValueError, RecursionError):
            raise TaskError(
                "model_output", "Provider supplied an unsupported structured selection.", Status.PARTIAL
            ) from None
