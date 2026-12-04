import asyncio
import json
import os
import urllib.error
import urllib.request
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import urlsplit

from .schemas import strict_json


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


def loopback(url: str) -> bool:
    return (urlsplit(url).hostname or "") in {"127.0.0.1", "localhost", "::1"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class HttpTransport:
    """Small JSON-over-HTTP client run in a worker thread so the event loop stays free."""

    def __init__(self, base_url: str, timeout: float, headers: dict[str, str] | None = None):
        parts = urlsplit(base_url)
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username
            or parts.password
        ):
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
        request = urllib.request.Request(
            self.base_url + path, data=data, method=method, headers=self.headers
        )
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


class OpenAICompatibleGateway:
    """Standalone mode: an OpenAI-compatible chat endpoint, e.g. a local OmniRoute gateway.

    Base URL, key and model come from arguments or the process environment only
    (CHRONOS_OPENAI_BASE_URL, CHRONOS_OPENAI_API_KEY, CHRONOS_OPENAI_MODEL). Remote endpoints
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
        url = (base_url or os.getenv("CHRONOS_OPENAI_BASE_URL") or "http://127.0.0.1:20128/v1").rstrip(
            "/"
        )
        if not loopback(url) and not allow_remote:
            raise ValueError("Remote providers need allow_remote=True (paid usage must be opted into).")
        key = api_key if api_key is not None else os.getenv("CHRONOS_OPENAI_API_KEY", "")
        self.model = model or os.getenv("CHRONOS_OPENAI_MODEL") or "auto"
        self.http = HttpTransport(url, timeout, {"Authorization": f"Bearer {key}"} if key else None)

    async def diagnostics(self) -> dict:
        data = await self.http.request("GET", "/models")
        models = [m.get("id") for m in data.get("data", [])]
        return {
            "provider": "openai_compatible",
            "reachable": True,
            "selected_model": self.model,
            "model_available": self.model in models or self.model == "auto",
            "installed_models": models[:20],
        }

    async def complete(self, request: ModelRequest) -> ModelReply:
        body: dict[str, Any] = {
            "model": request.model or self.model,
            "messages": request.messages,
            "max_tokens": request.max_tokens,
            "temperature": 0,
        }
        if request.schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "chronos_plan", "schema": request.schema},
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
        reply = ModelReply(
            message.get("content") or "",
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
            calls,
        )
        if data.get("model"):
            reply.model = data["model"]  # type: ignore[attr-defined]  # provider-reported identifier
        return reply
