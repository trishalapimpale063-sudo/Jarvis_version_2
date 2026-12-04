"""Provider-neutral model access compatible with the ATLAS gateway contract.

Any object with ``async complete(request) -> reply`` works. TITAN reads replies by
attribute (content, input_tokens, output_tokens, tool_calls), so a JARVIS adapter built
for ATLAS's ModelRequest/ModelReply classes serves TITAN unchanged. Rate-limit
exceptions are recognised by class name ``RateLimited`` plus a ``retry_after`` attribute.

Standalone transports use only the standard library (urllib in a worker thread) and
default to loopback hosts. Nothing here reads JARVIS configuration or credentials.
"""

import asyncio
import json
import os
import urllib.error
import urllib.request
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlsplit

from .schemas import Status, TaskError, strict_json
from .tools.contracts import check_schema


@dataclass(frozen=True)
class ModelRequest:
    messages: list[dict]
    schema: dict
    max_tokens: int
    model: str | None = None
    tools: tuple[dict, ...] = ()


@dataclass
class ModelReply:
    content: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    tool_calls: list[dict] = field(default_factory=list)


class ModelGateway(Protocol):
    async def complete(self, request: ModelRequest) -> ModelReply: ...


class StreamingGateway(ModelGateway, Protocol):
    def stream(self, request: ModelRequest) -> AsyncIterator[ModelReply]: ...


class RateLimited(Exception):
    def __init__(self, retry_after: float = 0.25):
        super().__init__("rate limited")
        self.retry_after = retry_after


def is_rate_limit(exc: BaseException) -> bool:
    return type(exc).__name__ == "RateLimited" and hasattr(exc, "retry_after")


class MockGateway:
    """Deterministic fixtures for tests and offline development.

    ``reply`` replays one ModelReply (or a list, one per call). Without fixtures the
    responder builds a cautious analysis from the prompt payload itself: it restates
    user-supplied facts, cites only evidence IDs present in the prompt and labels
    everything else as a hypothesis. It never contributes figures.
    """

    def __init__(self, reply: ModelReply | list[ModelReply] | None = None, delay: float = 0):
        self.replies = list(reply) if isinstance(reply, list) else ([reply] if reply else [])
        self.delay = delay
        self.requests: list[ModelRequest] = []

    async def complete(self, request: ModelRequest) -> ModelReply:
        self.requests.append(request)
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.replies:
            return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        payload = strict_json(request.messages[-1]["content"])
        if "categories_available" in payload:
            return ModelReply(json.dumps({"categories": payload["categories_available"][:1]}), 40, 8)
        if "baseline_question" in payload:
            return ModelReply(json.dumps({"answer": "Mock baseline: no analysis available offline."}), 30, 10)
        return ModelReply(json.dumps(mock_analysis(payload)), 200, 120)

    async def stream(self, request: ModelRequest) -> AsyncIterator[ModelReply]:
        yield await self.complete(request)


def mock_analysis(payload: dict) -> dict:
    brief = payload.get("brief") or {}
    evidence_ids = [s["id"] for s in payload.get("evidence", []) if s["id"].startswith("doc-")]
    claims = []
    if brief.get("target_customer"):
        claims.append(
            {
                "text": f"The intended customer is {brief['target_customer']}.",
                "basis": "user_supplied",
                "source_ids": ["task-input"],
                "topic": "customer",
            }
        )
    if brief.get("problem"):
        claims.append(
            {
                "text": f"The stated problem is: {brief['problem']}.",
                "basis": "user_supplied",
                "source_ids": ["task-input"],
                "topic": "problem",
            }
        )
    for sid in evidence_ids[:2]:
        claims.append(
            {
                "text": f"Evidence item {sid} is relevant to the objective and should be reviewed in full.",
                "basis": "research_estimate",
                "source_ids": [sid],
                "topic": "market",
            }
        )
    claims.append(
        {
            "text": "Customers may currently solve this problem with existing tools, services or manual work.",
            "basis": "hypothesis",
            "source_ids": [],
            "topic": "alternatives",
        }
    )
    return {
        "claims": claims,
        "recommendations": [
            {
                "text": "Test the riskiest assumption with a low-cost experiment before building further.",
                "rationale": "Untested demand is the main uncertainty in the supplied brief.",
            }
        ],
        "risks": ["Demand has not been demonstrated with paying customers."],
        "assumptions": ["The supplied brief reflects the current plan."],
        "questions": [],
        "validation_experiments": [
            {
                "hypothesis": "Target customers experience the stated problem often enough to pay for a solution.",
                "method": "interviews",
                "success_signal": "Interviewees describe recent, costly attempts to solve the problem.",
            }
        ],
        "delegations": [],
    }


def loopback(url: str) -> bool:
    return (urlsplit(url).hostname or "") in {"127.0.0.1", "localhost", "::1"}


class HttpTransport:
    """Small JSON-over-HTTP client run in a worker thread so the event loop stays free."""

    def __init__(self, base_url: str, timeout: float, headers: dict[str, str] | None = None):
        parts = urlsplit(base_url)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
            raise ValueError("Use an http(s) base URL without embedded credentials.")
        if parts.scheme == "http" and not loopback(base_url):
            raise ValueError("Plain HTTP is accepted for loopback hosts only.")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.headers = {"Content-Type": "application/json", **(headers or {})}
        # No proxy inheritance and no redirects: a redirect could forward an auth header.
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())

    def _call(self, method: str, path: str, body: dict | None) -> tuple[int, dict[str, str], bytes]:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base_url + path, data=data, method=method, headers=self.headers)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                return response.status, dict(response.headers), response.read(2_000_001)
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers or {}), b""

    async def request(self, method: str, path: str, body: dict | None = None) -> Any:
        status, headers, raw = await asyncio.to_thread(self._call, method, path, body)
        if status == 429:
            delay = headers.get("Retry-After", "1")
            raise RateLimited(float(delay) if delay.isdigit() else 1.0)
        if status >= 300:
            raise ConnectionError(f"Provider returned HTTP {status}.")
        if len(raw) > 2_000_000:
            raise ConnectionError("Provider response exceeded 2 MB.")
        return strict_json(raw.decode("utf-8"))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class OllamaGateway:
    """Standalone mode: an installed Ollama model on loopback."""

    def __init__(self, model: str | None = None, port: int | str | None = None, timeout: float = 30):
        self.model = model or os.getenv("TITAN_OLLAMA_MODEL")
        port_number = int(port or os.getenv("TITAN_OLLAMA_PORT", "11434"))
        if not 1 <= port_number <= 65535:
            raise ValueError("Expected a loopback port between 1 and 65535.")
        self.http = HttpTransport(f"http://127.0.0.1:{port_number}", timeout)

    async def diagnostics(self) -> dict:
        data = await self.http.request("GET", "/api/tags")
        models = [item["name"] for item in data.get("models", [])]
        return {"reachable": True, "selected_model": self.model, "model_available": self.model in models}

    async def complete(self, request: ModelRequest) -> ModelReply:
        model = request.model or self.model
        if not model:
            raise TaskError("model_missing", "Select an installed Ollama model.", Status.BLOCKED)
        body: dict[str, Any] = {
            "model": model,
            "stream": False,
            "messages": request.messages,
            "format": request.schema,
            "options": {"temperature": 0, "num_predict": request.max_tokens},
        }
        if request.tools:
            body["tools"] = list(request.tools)
        data = await self.http.request("POST", "/api/chat", body)
        message = data["message"]
        return ModelReply(
            message["content"], data.get("prompt_eval_count"), data.get("eval_count"), message.get("tool_calls", [])
        )


class OpenAICompatibleGateway:
    """Standalone mode: an OpenAI-compatible chat endpoint, e.g. a local OmniRoute gateway.

    The base URL and key come from the process environment only (TITAN_OPENAI_BASE_URL,
    TITAN_OPENAI_API_KEY, TITAN_OPENAI_MODEL). Remote endpoints require HTTPS and an
    explicit ``allow_remote=True`` so a paid provider is never used by accident.
    """

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        timeout: float = 45,
        allow_remote: bool = False,
    ):
        url = (base_url or os.getenv("TITAN_OPENAI_BASE_URL") or "http://127.0.0.1:20128/v1").rstrip("/")
        if not loopback(url) and not allow_remote:
            raise ValueError("Remote providers need allow_remote=True (paid usage must be opted into).")
        key = api_key if api_key is not None else os.getenv("TITAN_OPENAI_API_KEY", "")
        self.model = model or os.getenv("TITAN_OPENAI_MODEL") or "auto"
        self.http = HttpTransport(url, timeout, {"Authorization": f"Bearer {key}"} if key else None)

    async def diagnostics(self) -> dict:
        data = await self.http.request("GET", "/models")
        models = [m.get("id") for m in data.get("data", [])]
        return {"reachable": True, "selected_model": self.model, "model_available": self.model in models or self.model == "auto"}

    async def complete(self, request: ModelRequest) -> ModelReply:
        body: dict[str, Any] = {
            "model": request.model or self.model,
            "messages": request.messages,
            "max_tokens": request.max_tokens,
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "titan_output", "schema": request.schema},
            },
        }
        if request.tools:
            body["tools"] = list(request.tools)
        data = await self.http.request("POST", "/chat/completions", body)
        message = data["choices"][0]["message"]
        usage = data.get("usage") or {}
        calls = [
            {"function": {"name": c["function"]["name"], "arguments": c["function"]["arguments"]}}
            for c in message.get("tool_calls") or []
        ]
        return ModelReply(message.get("content") or "", usage.get("prompt_tokens"), usage.get("completion_tokens"), calls)


async def request_model(gateway: Any, request: ModelRequest, req: Any, ctx: Any, usage: dict) -> Any:
    """Count actual submissions. Retry explicit rate refusals only, within the task budget."""
    attempts = min(req.max_model_calls, ctx.retry_limit + 1)
    for attempt in range(attempts):
        if usage["model_calls"] >= req.max_model_calls or request.max_tokens <= 0:
            break
        usage["model_calls"] += 1
        try:
            async with asyncio.timeout(ctx.model_timeout):
                reply = await gateway.complete(request)
        except TaskError:
            raise
        except TimeoutError as exc:
            raise TaskError("model_timeout", "Model timed out.", Status.PARTIAL) from exc
        except Exception as exc:
            if is_rate_limit(exc):
                if attempt >= attempts - 1:
                    raise TaskError("rate_limit", "Model rate limit reached.", Status.PARTIAL) from exc
                await asyncio.sleep(min(5.0, max(0.0, float(getattr(exc, "retry_after", 1)))))
                continue
            raise TaskError(
                "model_unavailable", "The configured gateway could not complete the request.", Status.PARTIAL
            ) from exc
        content = getattr(reply, "content", None)
        if not isinstance(content, str) or len(content) > 65536:
            raise TaskError("model_output", "Invalid model response envelope.", Status.PARTIAL)
        for key in ("input_tokens", "output_tokens"):
            n = getattr(reply, key, None)
            if n is not None:
                if type(n) is not int or n < 0:
                    raise TaskError("model_output", "Invalid provider usage.", Status.PARTIAL)
                usage[key] += n
        if getattr(reply, "input_tokens", None) is not None and getattr(reply, "output_tokens", None) is not None:
            usage["usage_reported_calls"] += 1
        out_tokens = getattr(reply, "output_tokens", None)
        if out_tokens is not None and out_tokens > request.max_tokens:
            raise TaskError("model_output", "Model response exceeded its token contract.", Status.PARTIAL)
        return reply
    raise TaskError("model_budget", "No model budget available.", Status.PARTIAL)


def decode_structured(reply: Any, schema: dict, function_name: str) -> dict:
    """Read a JSON object from content or a single matching function call, then validate it."""
    calls = getattr(reply, "tool_calls", None) or []
    if calls:
        if len(calls) != 1 or calls[0]["function"]["name"] != function_name:
            raise ValueError("Unexpected function call.")
        data = calls[0]["function"]["arguments"]
        if isinstance(data, str):
            data = strict_json(data)
    else:
        text = reply.content.strip()
        if text.startswith("```"):
            text = text.strip("`").removeprefix("json").strip()
        data = strict_json(text)
    check_schema(data, schema, output=True)
    return data


async def structured_call(
    gateway: Any,
    messages: list[dict],
    schema: dict,
    function_name: str,
    req: Any,
    ctx: Any,
    usage: dict,
    repairs: int = 1,
) -> dict:
    """One schema-bound request plus at most ``repairs`` correction requests."""
    tool = {
        "type": "function",
        "function": {"name": function_name, "description": "Return the structured result.", "parameters": schema},
    }
    history = list(messages)
    for attempt in range(repairs + 1):
        request = ModelRequest(history, schema, min(req.max_output_tokens, 4000), ctx.model, (tool,))
        reply = await request_model(gateway, request, req, ctx, usage)
        try:
            return decode_structured(reply, schema, function_name)
        except (ValueError, TypeError, KeyError, IndexError, TaskError, RecursionError) as exc:
            if attempt >= repairs or usage["model_calls"] >= req.max_model_calls:
                raise TaskError(
                    "model_output", "Model output did not satisfy the required schema.", Status.PARTIAL
                ) from exc
            history = [
                *messages,
                {"role": "assistant", "content": str(getattr(reply, "content", ""))[:4000]},
                {"role": "user", "content": "Return only one JSON object that satisfies the schema. No prose."},
            ]
    raise TaskError("model_output", "Model output did not satisfy the required schema.", Status.PARTIAL)
