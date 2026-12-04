import asyncio

import json
import os
import urllib.error
import urllib.request
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlsplit

from .validation import check_schema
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


class MockGateway:
    """Replay a structured fixture without network access."""

    def __init__(self, reply=None):
        self.reply = reply
        self.requests = []

    async def complete(self, request):
        self.requests.append(request)
        return self.reply or ModelReply('{"topic":"ellipse","mode":"beginner"}')

    async def stream(self, request):
        yield await self.complete(request)


def loopback(url: str) -> bool:
    return (urlsplit(url).hostname or "") in {"127.0.0.1", "localhost", "::1"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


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


class OllamaGateway:
    """Standalone mode: an installed Ollama model on loopback."""

    def __init__(self, model: str | None = None, port: int | str | None = None, timeout: float = 60):
        self.model = model or os.getenv("ATHENA_OLLAMA_MODEL")
        port_number = int(port or os.getenv("ATHENA_OLLAMA_PORT", "11434"))
        if not 1 <= port_number <= 65535:
            raise ValueError("Expected a loopback port between 1 and 65535.")
        self.http = HttpTransport(f"http://127.0.0.1:{port_number}", timeout)

    async def diagnostics(self) -> dict:
        data = await self.http.request("GET", "/api/tags")
        models = [item["name"] for item in data.get("models", [])]
        return {
            "provider": "ollama",
            "reachable": True,
            "selected_model": self.model,
            "model_available": self.model in models,
            "installed_models": models[:20],
        }

    async def complete(self, request: ModelRequest) -> ModelReply:
        model = request.model or self.model
        if not model:
            raise TaskError(
                "model_missing", "Select an installed Ollama model (ATHENA_OLLAMA_MODEL).", Status.BLOCKED
            )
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
            message["content"],
            data.get("prompt_eval_count"),
            data.get("eval_count"),
            message.get("tool_calls", []),
        )


class OpenAICompatibleGateway:
    """Standalone mode: an OpenAI-compatible chat endpoint, e.g. a local OmniRoute gateway.

    Base URL, key and model come from arguments or the process environment only
    (ATHENA_OPENAI_BASE_URL, ATHENA_OPENAI_API_KEY, ATHENA_OPENAI_MODEL). Remote endpoints
    need HTTPS and ``allow_remote=True`` so paid usage is never started by accident.
    """

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        timeout: float = 60,
        allow_remote: bool = False,
    ):
        url = (base_url or os.getenv("ATHENA_OPENAI_BASE_URL") or "http://127.0.0.1:20128/v1").rstrip("/")
        if not loopback(url) and not allow_remote:
            raise ValueError("Remote providers need allow_remote=True (paid usage must be opted into).")
        key = api_key if api_key is not None else os.getenv("ATHENA_OPENAI_API_KEY", "")
        self.model = model or os.getenv("ATHENA_OPENAI_MODEL") or "auto"
        self.http = HttpTransport(url, timeout, {"Authorization": f"Bearer {key}"} if key else None)

    async def diagnostics(self) -> dict:
        data = await self.http.request("GET", "/models")
        models = [m.get("id") for m in data.get("data", [])]
        return {
            "provider": "openai_compatible",
            "reachable": True,
            "selected_model": self.model,
            "model_available": self.model in models or self.model == "auto",
        }

    async def complete(self, request: ModelRequest) -> ModelReply:
        body: dict[str, Any] = {
            "model": request.model or self.model,
            "messages": request.messages,
            "max_tokens": request.max_tokens,
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "athena_output", "schema": request.schema},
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
        return ModelReply(
            message.get("content") or "", usage.get("prompt_tokens"), usage.get("completion_tokens"), calls
        )


# --------------------------------------------------------------------------- optional wrappers


class StreamingAdapter:
    """Consume a streaming gateway, forwarding text chunks to ``on_chunk`` (e.g. a UI)."""

    def __init__(self, inner: Any, on_chunk: Callable[[str], None]):
        self.inner, self.on_chunk = inner, on_chunk

    async def complete(self, request: ModelRequest) -> ModelReply:
        if not hasattr(self.inner, "stream"):
            return await self.inner.complete(request)
        parts: list[str] = []
        length = 0
        last: Any = None
        async for chunk in self.inner.stream(request):
            length += len(chunk.content)
            if length > 65536:
                raise ValueError("Stream exceeded the output limit.")
            parts.append(chunk.content)
            self.on_chunk(chunk.content)
            last = chunk
        return ModelReply(
            "".join(parts),
            getattr(last, "input_tokens", None),
            getattr(last, "output_tokens", None),
            list(getattr(last, "tool_calls", []) or []),
        )


# --------------------------------------------------------------------------- budgeted calls


def choose_model(depth: str, ctx: Any) -> tuple[str | None, str]:
    """Select the model for a reasoning depth. Never escalates without an explicit host grant."""
    if depth == "deep" and ctx.reasoning_model:
        if "deep_reasoning" in ctx.permissions:
            return ctx.reasoning_model, "Deep mode used the host-authorized reasoning model."
        return (
            ctx.model,
            "A reasoning model is configured but deep_reasoning was not granted; the default model was used.",
        )
    return ctx.model, "Default model."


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
                usage["rate_limited"] = usage.get("rate_limited", 0) + 1
                if attempt >= attempts - 1:
                    raise TaskError("rate_limit", "Model rate limit reached.", Status.PARTIAL) from exc
                await asyncio.sleep(min(5.0, max(0.0, float(getattr(exc, "retry_after", 1)))))
                continue
            raise TaskError(
                "model_unavailable", "The configured gateway could not complete the request.", Status.PARTIAL
            ) from exc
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
        if (
            getattr(reply, "input_tokens", None) is not None
            and getattr(reply, "output_tokens", None) is not None
        ):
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
    model: str | None = None,
    repairs: int = 0,
) -> dict:
    """One schema-bound request plus at most ``repairs`` correction requests, all inside the budget."""
    tool = {
        "type": "function",
        "function": {
            "name": function_name,
            "description": "Return the structured result.",
            "parameters": schema,
        },
    }
    history = list(messages)
    for attempt in range(repairs + 1):
        request = ModelRequest(
            history,
            schema,
            min(req.max_output_tokens, 4000),
            model if model is not None else ctx.model,
            (tool,),
        )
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
                {
                    "role": "user",
                    "content": "Return only one JSON object that satisfies the schema. No prose.",
                },
            ]
    raise TaskError("model_output", "Model output did not satisfy the required schema.", Status.PARTIAL)
