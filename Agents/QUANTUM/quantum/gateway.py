"""Provider-neutral model access compatible with the ATLAS/TITAN/NEXUS gateway contract.

Any object with ``async complete(request) -> reply`` works. QUANTUM reads replies by
attribute (content, input_tokens, output_tokens, tool_calls), so a JARVIS adapter written
for ATLAS's ModelRequest/ModelReply serves QUANTUM unchanged. Rate-limit exceptions are
recognised by class name ``RateLimited`` plus a ``retry_after`` attribute.

Mode A (standalone): OllamaGateway (loopback) or OpenAICompatibleGateway (loopback by
default, e.g. a local OmniRoute; remote only with allow_remote=True).
Mode B (JARVIS): the host injects its own gateway; QUANTUM needs no keys.
Mode C (mock): MockGateway replays fixtures or a scripted responder. It is a test double.

Data processing, statistics and classical ML never need a gateway.
"""

import asyncio
import hashlib
import http.client
import json
import os
import socket
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlsplit

from .contracts import check_schema
from .schemas import Status, TaskError, strict_json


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


# --------------------------------------------------------------------------- mock (Mode C)


class MockGateway:
    """Deterministic fixtures for tests and offline development.

    ``reply`` replays one ModelReply (or a list, one per call). ``responder`` is a callable
    ``(ModelRequest) -> ModelReply`` for scripted behaviour (e.g. a fake benchmark subject).
    Without either, QUANTUM's own structured prompts get cautious, figure-free answers and
    any other prompt gets the fixed text "MOCK RESPONSE". Mock output is never intelligence.
    """

    models = ("mock-model",)

    def __init__(self, reply: ModelReply | list[ModelReply] | None = None, responder: Callable[[ModelRequest], ModelReply] | None = None, delay: float = 0):
        self.replies = list(reply) if isinstance(reply, list) else ([reply] if reply else [])
        self.responder = responder
        self.delay = delay
        self.requests: list[ModelRequest] = []

    async def complete(self, request: ModelRequest) -> ModelReply:
        self.requests.append(request)
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.replies:
            return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if self.responder is not None:
            return self.responder(request)
        try:
            payload = strict_json(request.messages[-1]["content"])
        except (ValueError, KeyError, IndexError, TypeError):
            return ModelReply("MOCK RESPONSE", 10, 2)
        task = payload.get("task") if isinstance(payload, dict) else None
        if task == "classify_mode":
            return ModelReply(json.dumps({"mode": payload["modes_available"][0]}), 40, 6)
        if task == "parse_objective":
            return ModelReply(json.dumps({"target": None, "features": [], "group_column": None, "time_column": None, "intent": "explore"}), 60, 20)
        if task == "research":
            return ModelReply(json.dumps({"explanation": "Mock explanation: see the cited reference notes.", "note_ids": payload.get("note_ids", [])[:3], "open_questions": []}), 120, 30)
        return ModelReply("MOCK RESPONSE", 10, 2)

    async def stream(self, request: ModelRequest) -> AsyncIterator[ModelReply]:
        yield await self.complete(request)

    async def diagnostics(self) -> dict:
        return {"provider": "mock", "reachable": True, "selected_model": self.models[0], "model_available": True, "installed_models": list(self.models)}


# --------------------------------------------------------------------------- transports (Mode A)


def loopback(url: str) -> bool:
    return (urlsplit(url).hostname or "") in {"127.0.0.1", "localhost", "::1"}


class HttpTransport:
    """Small JSON-over-HTTP client run in a worker thread so the event loop stays free.

    Uses http.client directly: no proxy inheritance and no redirect following (a redirect could
    forward an auth header). When the awaiting task is cancelled or times out, the connection is
    closed from the event loop. That unblocks the worker thread immediately (no thread lingering
    until the socket timeout, which also held up process exit) and tells the provider the client
    has gone, so a local server such as Ollama stops generating for an abandoned request.
    """

    def __init__(self, base_url: str, timeout: float, headers: dict[str, str] | None = None):
        parts = urlsplit(base_url)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
            raise ValueError("Use an http(s) base URL without embedded credentials.")
        if parts.scheme == "http" and not loopback(base_url):
            raise ValueError("Plain HTTP is accepted for loopback hosts only.")
        self.base_url = base_url.rstrip("/")
        self.parts = urlsplit(self.base_url)
        self.timeout = timeout
        self.headers = {"Content-Type": "application/json", **(headers or {})}

    def _call(self, method: str, path: str, body: dict | None, holder: dict) -> tuple[int, dict[str, str], bytes]:
        data = None if body is None else json.dumps(body).encode()
        cls = http.client.HTTPSConnection if self.parts.scheme == "https" else http.client.HTTPConnection
        conn = cls(self.parts.hostname, self.parts.port, timeout=self.timeout)
        holder["conn"] = conn
        try:
            conn.request(method, (self.parts.path or "") + path, body=data, headers=self.headers)
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read(2_000_001)
        finally:
            conn.close()

    async def request(self, method: str, path: str, body: dict | None = None) -> Any:
        holder: dict = {}
        try:
            status, headers, raw = await asyncio.to_thread(self._call, method, path, body, holder)
        except asyncio.CancelledError:
            conn = holder.get("conn")
            if conn is not None:
                sock = conn.sock
                try:
                    if sock is not None:
                        sock.shutdown(socket.SHUT_RDWR)  # wakes the blocked recv in the worker thread
                except OSError:
                    pass
                conn.close()
            raise
        except OSError as exc:
            raise ConnectionError(f"Provider connection failed: {type(exc).__name__}.") from exc
        if status == 429:
            delay = headers.get("Retry-After", "1")
            raise RateLimited(float(delay) if delay.isdigit() else 1.0)
        if status >= 300:
            raise ConnectionError(f"Provider returned HTTP {status}.")
        if len(raw) > 2_000_000:
            raise ConnectionError("Provider response exceeded 2 MB.")
        return strict_json(raw.decode("utf-8"))


class OllamaGateway:
    """Standalone mode: an installed Ollama model on loopback."""

    def __init__(self, model: str | None = None, port: int | str | None = None, timeout: float = 60, num_ctx: int | None = None):
        self.model = model or os.getenv("QUANTUM_OLLAMA_MODEL")
        self.num_ctx = num_ctx  # Ollama silently truncates prompts beyond its context window; set this for long prompts
        port_number = int(port or os.getenv("QUANTUM_OLLAMA_PORT", "11434"))
        if not 1 <= port_number <= 65535:
            raise ValueError("Expected a loopback port between 1 and 65535.")
        self.http = HttpTransport(f"http://127.0.0.1:{port_number}", timeout)

    async def diagnostics(self) -> dict:
        data = await self.http.request("GET", "/api/tags")
        models = [item["name"] for item in data.get("models", [])]
        return {"provider": "ollama", "reachable": True, "selected_model": self.model, "model_available": self.model in models, "installed_models": models[:20]}

    async def complete(self, request: ModelRequest) -> ModelReply:
        model = request.model or self.model
        if not model:
            raise TaskError("model_missing", "Select an installed Ollama model (QUANTUM_OLLAMA_MODEL).", Status.BLOCKED)
        body: dict[str, Any] = {"model": model, "stream": False, "messages": request.messages, "options": {"temperature": 0, "num_predict": request.max_tokens}}
        if self.num_ctx:
            body["options"]["num_ctx"] = int(self.num_ctx)
        if request.schema:
            body["format"] = request.schema
        if request.tools:
            body["tools"] = list(request.tools)
        data = await self.http.request("POST", "/api/chat", body)
        message = data["message"]
        reply = ModelReply(message["content"], data.get("prompt_eval_count"), data.get("eval_count"), message.get("tool_calls", []))
        if data.get("model"):
            reply.model = data["model"]  # type: ignore[attr-defined]  # provider-reported identifier
        return reply


class OpenAICompatibleGateway:
    """Standalone mode: an OpenAI-compatible chat endpoint, e.g. a local OmniRoute gateway.

    Base URL, key and model come from arguments or the process environment only
    (QUANTUM_OPENAI_BASE_URL, QUANTUM_OPENAI_API_KEY, QUANTUM_OPENAI_MODEL). Remote endpoints
    need HTTPS and ``allow_remote=True`` so paid usage is never started by accident.
    """

    def __init__(self, base_url: str | None = None, model: str | None = None, api_key: str | None = None, timeout: float = 60, allow_remote: bool = False):
        url = (base_url or os.getenv("QUANTUM_OPENAI_BASE_URL") or "http://127.0.0.1:20128/v1").rstrip("/")
        if not loopback(url) and not allow_remote:
            raise ValueError("Remote providers need allow_remote=True (paid usage must be opted into).")
        key = api_key if api_key is not None else os.getenv("QUANTUM_OPENAI_API_KEY", "")
        self.model = model or os.getenv("QUANTUM_OPENAI_MODEL") or "auto"
        self.http = HttpTransport(url, timeout, {"Authorization": f"Bearer {key}"} if key else None)

    async def diagnostics(self) -> dict:
        data = await self.http.request("GET", "/models")
        models = [m.get("id") for m in data.get("data", [])]
        return {"provider": "openai_compatible", "reachable": True, "selected_model": self.model, "model_available": self.model in models or self.model == "auto", "installed_models": models[:20]}

    async def complete(self, request: ModelRequest) -> ModelReply:
        body: dict[str, Any] = {"model": request.model or self.model, "messages": request.messages, "max_tokens": request.max_tokens, "temperature": 0}
        if request.schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "quantum_output", "schema": request.schema}}
        if request.tools:
            body["tools"] = list(request.tools)
        data = await self.http.request("POST", "/chat/completions", body)
        message = data["choices"][0]["message"]
        usage = data.get("usage") or {}
        calls = [{"function": {"name": c["function"]["name"], "arguments": c["function"]["arguments"]}} for c in message.get("tool_calls") or []]
        reply = ModelReply(message.get("content") or "", usage.get("prompt_tokens"), usage.get("completion_tokens"), calls)
        if data.get("model"):
            reply.model = data["model"]  # type: ignore[attr-defined]  # provider-reported identifier
        return reply


# --------------------------------------------------------------------------- optional wrappers


@dataclass
class CachedReply(ModelReply):
    cached: bool = True


class CachedGateway:
    """Host-side LRU cache for identical requests. Cache hits are not counted as model calls."""

    def __init__(self, inner: Any, max_entries: int = 64):
        self.inner, self.max_entries = inner, max_entries
        self.store: dict[str, ModelReply] = {}

    @staticmethod
    def key(request: ModelRequest) -> str:
        raw = json.dumps([request.model, request.messages, request.schema, request.max_tokens, list(request.tools)], sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()

    async def complete(self, request: ModelRequest) -> ModelReply:
        k = self.key(request)
        if k in self.store:
            hit = self.store.pop(k)
            self.store[k] = hit
            return CachedReply(hit.content, None, None, list(hit.tool_calls))
        reply = await self.inner.complete(request)
        self.store[k] = reply
        while len(self.store) > self.max_entries:
            self.store.pop(next(iter(self.store)))
        return reply


class StreamingAdapter:
    """Consume a streaming gateway, forwarding text chunks to ``on_chunk`` (e.g. a UI)."""

    def __init__(self, inner: Any, on_chunk: Callable[[str], None]):
        self.inner, self.on_chunk = inner, on_chunk

    async def complete(self, request: ModelRequest) -> ModelReply:
        if not hasattr(self.inner, "stream"):
            return await self.inner.complete(request)
        parts: list[str] = []
        last: Any = None
        async for chunk in self.inner.stream(request):
            parts.append(chunk.content)
            self.on_chunk(chunk.content)
            last = chunk
        return ModelReply("".join(parts), getattr(last, "input_tokens", None), getattr(last, "output_tokens", None), list(getattr(last, "tool_calls", []) or []))


# --------------------------------------------------------------------------- budgeted calls


def choose_model(deep: bool, ctx: Any) -> tuple[str | None, str]:
    """Select the model for a reasoning depth. Never escalates without an explicit host grant."""
    if deep and ctx.reasoning_model:
        if "deep_reasoning" in ctx.permissions:
            return ctx.reasoning_model, "Deep mode used the host-authorised reasoning model."
        return ctx.model, "A reasoning model is configured but deep_reasoning was not granted; the default model was used."
    return ctx.model, "Default model."


async def request_model(gateway: Any, request: ModelRequest, req: Any, ctx: Any, usage: dict) -> Any:
    """Count actual submissions. Retry explicit rate refusals only, within the task budget."""
    attempts = min(req.max_model_calls, ctx.retry_limit + 1)
    for attempt in range(attempts):
        if usage["model_calls"] >= req.max_model_calls or request.max_tokens <= 0:
            break
        if ctx.cancel is not None and ctx.cancel.is_set():
            raise asyncio.CancelledError
        usage["model_calls"] += 1
        try:
            async with asyncio.timeout(ctx.model_timeout):
                reply = await gateway.complete(request)
        except TaskError:
            raise
        except TimeoutError as exc:
            raise TaskError("model_timeout", "Model timed out.", Status.PARTIAL) from exc
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if is_rate_limit(exc):
                usage["rate_limited"] = usage.get("rate_limited", 0) + 1
                if attempt >= attempts - 1:
                    raise TaskError("rate_limit", "Model rate limit reached.", Status.PARTIAL) from exc
                await asyncio.sleep(min(5.0, max(0.0, float(getattr(exc, "retry_after", 1)))))
                continue
            raise TaskError("model_unavailable", "The configured gateway could not complete the request.", Status.PARTIAL) from exc
        if getattr(reply, "cached", False):
            usage["model_calls"] -= 1
            usage["cache_hits"] = usage.get("cache_hits", 0) + 1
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


async def structured_call(gateway: Any, messages: list[dict], schema: dict, function_name: str, req: Any, ctx: Any, usage: dict, model: str | None = None, repairs: int = 0) -> dict:
    """One schema-bound request plus at most ``repairs`` correction requests, all inside the budget."""
    tool = {"type": "function", "function": {"name": function_name, "description": "Return the structured result.", "parameters": schema}}
    history = list(messages)
    for attempt in range(repairs + 1):
        request = ModelRequest(history, schema, min(req.max_output_tokens, 4000), model if model is not None else ctx.model, (tool,))
        reply = await request_model(gateway, request, req, ctx, usage)
        try:
            return decode_structured(reply, schema, function_name)
        except (ValueError, TypeError, KeyError, IndexError, TaskError, RecursionError) as exc:
            if attempt >= repairs or usage["model_calls"] >= req.max_model_calls:
                raise TaskError("model_output", "Model output did not satisfy the required schema.", Status.PARTIAL) from exc
            history = [
                *messages,
                {"role": "assistant", "content": str(getattr(reply, "content", ""))[:4000]},
                {"role": "user", "content": "Return only one JSON object that satisfies the schema. No prose."},
            ]
    raise TaskError("model_output", "Model output did not satisfy the required schema.", Status.PARTIAL)
