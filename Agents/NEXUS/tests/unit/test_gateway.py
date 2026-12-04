import asyncio
import json
import unittest

from nexus.gateway import (
    CachedGateway,
    HttpTransport,
    MockGateway,
    ModelReply,
    ModelRequest,
    OpenAICompatibleGateway,
    StreamingAdapter,
    choose_model,
    request_model,
    structured_call,
)
from nexus.schemas import ExecutionContext, TaskError, TaskRequest

from ..helpers import request

REQ = TaskRequest.parse(request(max_model_calls=3))
SCHEMA = {"type": "object", "properties": {"a": {"type": "integer"}}, "required": ["a"], "additionalProperties": False}


def usage():
    return {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "usage_reported_calls": 0, "tools": []}


class RateLimited(Exception):  # shaped like ATLAS's exception: matched by class name and retry_after
    def __init__(self):
        self.retry_after = 0


OK_REPLY = ModelReply('{"a": 1}', 5, 3)


class Flaky:
    def __init__(self, failures, reply=OK_REPLY):
        self.failures, self.reply, self.calls = failures, reply, 0

    async def complete(self, request):
        self.calls += 1
        if self.calls <= self.failures:
            raise RateLimited()
        return self.reply


def call(gw, req=REQ, ctx=None, u=None, max_tokens=100):
    u = u if u is not None else usage()
    reply = asyncio.run(request_model(gw, ModelRequest([{"role": "user", "content": "{}"}], SCHEMA, max_tokens), req, ctx or ExecutionContext(retry_limit=1), u))
    return reply, u


class GatewayTests(unittest.TestCase):
    def test_retry_and_accounting(self):
        reply, u = call(Flaky(1))
        self.assertEqual((u["model_calls"], u["input_tokens"], u["output_tokens"], u["usage_reported_calls"], u["rate_limited"]), (2, 5, 3, 1, 1))
        with self.assertRaises(TaskError) as cm:
            call(Flaky(5))
        self.assertEqual(cm.exception.code, "rate_limit")

    def test_budget_timeout_and_contract(self):
        with self.assertRaises(TaskError) as cm:
            call(Flaky(0), TaskRequest.parse(request(max_model_calls=0)))
        self.assertEqual(cm.exception.code, "model_budget")
        with self.assertRaises(TaskError) as cm:
            call(MockGateway(delay=1), ctx=ExecutionContext(model_timeout=0.05))
        self.assertEqual(cm.exception.code, "model_timeout")
        for bad in (ModelReply('{"a":1}', -1, 2), ModelReply('{"a":1}', 1, 500), ModelReply(None)):
            with self.assertRaises(TaskError):
                call(Flaky(0, bad))

    def test_structured_call_repair_and_function_calls(self):
        gw = MockGateway([ModelReply("not json", 1, 1), ModelReply('{"a": 2}', 1, 1)])
        u = usage()
        data = asyncio.run(structured_call(gw, [{"role": "user", "content": "{}"}], SCHEMA, "fn", REQ, ExecutionContext(), u, repairs=1))
        self.assertEqual((data, u["model_calls"]), ({"a": 2}, 2))
        fc = MockGateway(ModelReply("", 1, 1, [{"function": {"name": "fn", "arguments": json.dumps({"a": 3})}}]))
        self.assertEqual(asyncio.run(structured_call(fc, [], SCHEMA, "fn", REQ, ExecutionContext(), usage())), {"a": 3})
        with self.assertRaises(TaskError):
            asyncio.run(structured_call(MockGateway(ModelReply('{"a": "x"}', 1, 1)), [], SCHEMA, "fn", REQ, ExecutionContext(), usage()))

    def test_cache_hits_are_not_model_calls(self):
        inner = Flaky(0)
        gw = CachedGateway(inner)
        u = usage()
        call(gw, u=u)
        call(gw, u=u)
        self.assertEqual((inner.calls, u["model_calls"], u["cache_hits"], u["input_tokens"]), (1, 1, 1, 5))

    def test_streaming_adapter(self):
        class Streamer:
            async def stream(self, request):
                for part, last in (('{"a"', False), (": 7}", True)):
                    yield ModelReply(part, 9 if last else None, 4 if last else None)

        chunks = []
        reply, u = call(StreamingAdapter(Streamer(), chunks.append))
        self.assertEqual((reply.content, chunks, u["input_tokens"]), ('{"a": 7}', ['{"a"', ": 7}"], 9))

    def test_transport_safety(self):
        for url in ("http://example.com/v1", "https://user:pw@example.com", "ftp://127.0.0.1"):
            with self.assertRaises(ValueError):
                HttpTransport(url, 1)
        HttpTransport("http://127.0.0.1:11434", 1)
        with self.assertRaises(ValueError):
            OpenAICompatibleGateway(base_url="https://api.example.com/v1")
        self.assertIsNotNone(OpenAICompatibleGateway(base_url="https://api.example.com/v1", allow_remote=True, api_key="test"))

    def test_model_selection_policy(self):
        self.assertEqual(choose_model("deep", ExecutionContext(model="m", reasoning_model="r"))[0], "m")
        self.assertEqual(choose_model("deep", ExecutionContext(model="m", reasoning_model="r", permissions=frozenset({"deep_reasoning"})))[0], "r")
        self.assertEqual(choose_model("standard", ExecutionContext(model="m", reasoning_model="r", permissions=frozenset({"deep_reasoning"})))[0], "m")


if __name__ == "__main__":
    unittest.main()
