"""Provider-neutral requests and optional loopback Ollama transport."""

import asyncio
import json
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Protocol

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
    def __init__(self, retry_after=0.25):
        self.retry_after = retry_after


class MockGateway:
    """Select from evidence IDs present in the actual prompt, or replay a fixture."""

    def __init__(self, reply=None):
        self.reply = reply

    async def complete(self, request):
        if self.reply is not None:
            return self.reply
        payload = strict_json(request.messages[-1]["content"])
        ids = [item["id"] for item in payload.get("notes", [])]
        return ModelReply(json.dumps({"ids": ids}))

    async def stream(self, request):
        yield await self.complete(request)


class OllamaGateway:
    def __init__(self, model=None, port=None, timeout=15):
        self.model = model or os.getenv("ATLAS_OLLAMA_MODEL")
        self.port = int(port or os.getenv("ATLAS_OLLAMA_PORT", "11434"))
        if not 1 <= self.port <= 65535:
            raise ValueError("Expected a loopback port between 1 and 65535.")
        self.timeout = timeout

    def client(self):
        try:
            import httpx
        except ImportError as exc:
            raise TaskError("provider_dependency", "Install the ollama extra.", Status.BLOCKED) from exc
        return httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{self.port}",
            timeout=self.timeout,
            trust_env=False,
            follow_redirects=False,
        )

    async def diagnostics(self):
        async with self.client() as client:
            response = await client.get("/api/tags")
            response.raise_for_status()
            models = [item["name"] for item in response.json()["models"]]
            return {
                "reachable": True,
                "selected_model": self.model,
                "model_available": self.model in models,
            }

    def payload(self, req, stream):
        model = req.model or self.model
        if not model:
            raise TaskError("model_missing", "Select an installed Ollama model.", Status.BLOCKED)
        payload = {
            "model": model,
            "stream": stream,
            "messages": req.messages,
            "format": req.schema,
            "options": {"temperature": 0, "num_predict": req.max_tokens},
        }
        if req.tools:
            payload["tools"] = list(req.tools)
        return payload

    @staticmethod
    def decode(data):
        msg = data["message"]
        return ModelReply(
            msg["content"],
            data.get("prompt_eval_count"),
            data.get("eval_count"),
            msg.get("tool_calls", []),
        )

    @staticmethod
    def check(response):
        if response.status_code == 429:
            delay = response.headers.get("Retry-After", "1")
            raise RateLimited(float(delay) if delay.isdigit() else 1)
        response.raise_for_status()

    async def complete(self, request):
        async with self.client() as client:
            response = await client.post("/api/chat", json=self.payload(request, False))
            self.check(response)
            return self.decode(response.json())

    async def stream(self, request):
        async with self.client() as client:
            async with client.stream("POST", "/api/chat", json=self.payload(request, True)) as response:
                self.check(response)
                async for line in response.aiter_lines():
                    if line.strip():
                        yield self.decode(strict_json(line))


async def request_model(gateway, request, req, ctx, usage):
    """Count actual submissions. Retry explicit rate refusals only."""
    for attempt in range(min(req.max_model_calls, ctx.retry_limit + 1)):
        if usage["model_calls"] >= req.max_model_calls or request.max_tokens <= 0:
            break
        usage["model_calls"] += 1
        try:
            async with asyncio.timeout(ctx.model_timeout):
                reply = await gateway.complete(request)
        except RateLimited as exc:
            if attempt >= min(req.max_model_calls, ctx.retry_limit + 1) - 1:
                raise TaskError("rate_limit", "Model rate limit reached.", Status.PARTIAL) from exc
            await asyncio.sleep(min(5, max(0, exc.retry_after)))
            continue
        except TimeoutError as exc:
            raise TaskError("model_timeout", "Model timed out.", Status.PARTIAL) from exc
        except TaskError:
            raise
        except Exception as exc:
            raise TaskError(
                "model_unavailable",
                "The configured gateway could not complete the request.",
                Status.PARTIAL,
            ) from exc
        if not isinstance(reply, ModelReply):
            raise TaskError("model_output", "Invalid model response envelope.", Status.PARTIAL)
        for key in ("input_tokens", "output_tokens"):
            n = getattr(reply, key)
            if n is not None:
                if type(n) is not int or n < 0:
                    raise TaskError("model_output", "Invalid provider usage.", Status.PARTIAL)
                usage[key] += n
        if reply.input_tokens is not None and reply.output_tokens is not None:
            usage["usage_reported_calls"] += 1
        if (
            not isinstance(reply.content, str)
            or len(reply.content) > 65536
            or (reply.output_tokens is not None and reply.output_tokens > request.max_tokens)
        ):
            raise TaskError("model_output", "Model response exceeded its contract.", Status.PARTIAL)
        return reply
    raise TaskError("model_budget", "No model budget available.", Status.PARTIAL)
