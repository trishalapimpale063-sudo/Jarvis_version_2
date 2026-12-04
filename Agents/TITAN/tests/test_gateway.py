import asyncio
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from titan.gateway import (
    MockGateway,
    ModelReply,
    ModelRequest,
    OllamaGateway,
    OpenAICompatibleGateway,
    RateLimited,
    request_model,
    structured_call,
)
from titan.schemas import TaskError, TaskRequest
from titan.tools.contracts import obj

from .helpers import context

SCHEMA = obj({"answer": {"type": "string"}})


def req(**kw):
    return TaskRequest.parse({"protocol_version": "1.0", "task_id": "g", "agent_id": "titan", "query": "q", "objective": "o", **kw})


class Flaky:
    def __init__(self, failures, exc):
        self.failures, self.exc, self.calls = failures, exc, 0

    async def complete(self, request):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.exc
        return ModelReply('{"answer": "ok"}', 5, 3)


class Slow:
    async def complete(self, request):
        await asyncio.sleep(5)


class Handler(BaseHTTPRequestHandler):
    log = []

    def log_message(self, *args):
        pass

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        Handler.log.append(("GET", self.path, self.headers.get("Authorization")))
        if self.path == "/api/tags":
            self.reply(200, {"models": [{"name": "tiny"}]})
        elif self.path == "/v1/models":
            self.reply(200, {"data": [{"id": "gpt-local"}]})
        else:
            self.reply(404, {})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Handler.log.append(("POST", self.path, body))
        if self.path == "/api/chat":
            self.reply(200, {"message": {"content": '{"answer": "ollama"}'}, "prompt_eval_count": 11, "eval_count": 4})
        elif self.path == "/v1/chat/completions":
            if body["model"] == "busy":
                self.send_response(429)
                self.send_header("Retry-After", "0")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.reply(200, {"choices": [{"message": {"content": '{"answer": "openai"}'}}], "usage": {"prompt_tokens": 9, "completion_tokens": 2}})
        else:
            self.reply(404, {})


class GatewayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def call(self, gateway, task=None, ctx=None, usage=None):
        usage = usage if usage is not None else {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "usage_reported_calls": 0}
        request = ModelRequest([{"role": "user", "content": "{}"}], SCHEMA, 100)
        return asyncio.run(request_model(gateway, request, task or req(), ctx or context(retry_limit=2), usage)), usage

    def test_rate_limit_retry_counts_calls(self):
        gw = Flaky(1, RateLimited(0))
        reply, usage = self.call(gw)
        self.assertEqual((reply.content, usage["model_calls"], usage["usage_reported_calls"]), ('{"answer": "ok"}', 2, 1))
        with self.assertRaises(TaskError) as cm:
            self.call(Flaky(5, RateLimited(0)))
        self.assertEqual(cm.exception.code, "rate_limit")

    def test_budget_timeout_and_connection_errors(self):
        with self.assertRaises(TaskError) as cm:
            self.call(Flaky(0, None), task=req(max_model_calls=0))
        self.assertEqual(cm.exception.code, "model_budget")
        with self.assertRaises(TaskError) as cm:
            self.call(Slow(), ctx=context(model_timeout=0.05))
        self.assertEqual(cm.exception.code, "model_timeout")
        with self.assertRaises(TaskError) as cm:
            self.call(Flaky(5, ConnectionError("down")))
        self.assertEqual(cm.exception.code, "model_unavailable")

    def test_reply_contract(self):
        with self.assertRaises(TaskError):
            self.call(MockGateway(ModelReply("x", -1, 2)))
        with self.assertRaises(TaskError):
            self.call(MockGateway(ModelReply("x", 1, 500)))

    def test_structured_call_repairs_once(self):
        gw = MockGateway([ModelReply("not json"), ModelReply('{"answer": "fixed"}')])
        usage = {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "usage_reported_calls": 0}
        data = asyncio.run(structured_call(gw, [{"role": "user", "content": "{}"}], SCHEMA, "f", req(), context(), usage, repairs=1))
        self.assertEqual((data, usage["model_calls"]), ({"answer": "fixed"}, 2))
        with self.assertRaises(TaskError):
            asyncio.run(structured_call(MockGateway(ModelReply("nope")), [{"role": "user", "content": "{}"}], SCHEMA, "f", req(), context(), dict(usage, model_calls=0), repairs=0))
        call = ModelReply("", tool_calls=[{"function": {"name": "f", "arguments": '{"answer": "tool"}'}}])
        data = asyncio.run(structured_call(MockGateway(call), [{"role": "user", "content": "{}"}], SCHEMA, "f", req(), context(), dict(usage, model_calls=0)))
        self.assertEqual(data, {"answer": "tool"})

    def test_ollama_transport(self):
        gw = OllamaGateway("tiny", port=self.port, timeout=3)
        self.assertEqual(asyncio.run(gw.diagnostics())["model_available"], True)
        reply, usage = self.call(gw)
        self.assertEqual((reply.content, usage["input_tokens"], usage["output_tokens"]), ('{"answer": "ollama"}', 11, 4))
        posted = [entry for entry in Handler.log if entry[1] == "/api/chat"][-1][2]
        self.assertEqual((posted["format"], posted["options"]["num_predict"], posted["stream"]), (SCHEMA, 100, False))

    def test_openai_compatible_transport(self):
        gw = OpenAICompatibleGateway(f"http://127.0.0.1:{self.port}/v1", model="gpt-local", api_key="test-key", timeout=3)
        self.assertTrue(asyncio.run(gw.diagnostics())["model_available"])
        self.assertEqual(Handler.log[-1][2], "Bearer test-key")
        reply, usage = self.call(gw)
        self.assertEqual((reply.content, usage["output_tokens"]), ('{"answer": "openai"}', 2))
        busy = OpenAICompatibleGateway(f"http://127.0.0.1:{self.port}/v1", model="busy", timeout=3)
        with self.assertRaises(TaskError) as cm:
            self.call(busy, ctx=context(retry_limit=1))
        self.assertEqual(cm.exception.code, "rate_limit")

    def test_remote_and_plain_http_refused(self):
        with self.assertRaises(ValueError):
            OpenAICompatibleGateway("https://api.example.com/v1")
        with self.assertRaises(ValueError):
            OpenAICompatibleGateway("http://api.example.com/v1", allow_remote=True)
        with self.assertRaises(ValueError):
            OpenAICompatibleGateway("https://user:pw@api.example.com/v1", allow_remote=True)
        OpenAICompatibleGateway("https://api.example.com/v1", allow_remote=True)

    def test_unreachable_local_provider(self):
        with self.assertRaises(TaskError) as cm:
            self.call(OllamaGateway("tiny", port=1, timeout=1))
        self.assertEqual(cm.exception.code, "model_unavailable")


if __name__ == "__main__":
    unittest.main()
