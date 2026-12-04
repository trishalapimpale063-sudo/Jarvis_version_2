import asyncio
import json
import unittest

from quantum.contracts import obj
from quantum.gateway import CachedGateway, MockGateway, ModelReply, ModelRequest, StreamingAdapter, choose_model, request_model, structured_call
from quantum.schemas import ExecutionContext, TaskError, TaskRequest

from ..helpers import request

REQ = TaskRequest.parse(request("x", max_model_calls=3))
CTX = ExecutionContext(retry_limit=1, model="fast", reasoning_model="smart")
SCHEMA = obj({"mode": {"type": "string"}})


def usage() -> dict:
    return {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "usage_reported_calls": 0, "tools": []}


class GatewayTests(unittest.TestCase):
    def test_cache_hits_not_counted(self):
        gw = CachedGateway(MockGateway(ModelReply("hi", 3, 2)))
        u = usage()
        r = ModelRequest([{"role": "user", "content": "a"}], {}, 10)
        asyncio.run(request_model(gw, r, REQ, CTX, u))
        asyncio.run(request_model(gw, r, REQ, CTX, u))
        self.assertEqual((u["model_calls"], u["cache_hits"], u["input_tokens"]), (1, 1, 3))

    def test_streaming_adapter_forwards_chunks(self):
        class Streamer:
            async def stream(self, request):
                for part in ("ab", "cd"):
                    yield ModelReply(part, 4, 2)

            async def complete(self, request):
                raise AssertionError("stream should be used")

        seen = []
        reply = asyncio.run(StreamingAdapter(Streamer(), seen.append).complete(ModelRequest([], {}, 10)))
        self.assertEqual((reply.content, seen), ("abcd", ["ab", "cd"]))

    def test_structured_call_repairs_once_within_budget(self):
        gw = MockGateway([ModelReply("not json", 5, 5), ModelReply(json.dumps({"mode": "explore"}), 5, 5)])
        u = usage()
        out = asyncio.run(structured_call(gw, [{"role": "user", "content": "x"}], SCHEMA, "f", REQ, CTX, u, repairs=1))
        self.assertEqual((out, u["model_calls"]), ({"mode": "explore"}, 2))
        gw = MockGateway(ModelReply("still not json", 1, 1))
        with self.assertRaises(TaskError):
            asyncio.run(structured_call(gw, [], SCHEMA, "f", REQ, CTX, usage(), repairs=0))

    def test_function_call_replies_and_token_contract(self):
        gw = MockGateway(ModelReply("", 1, 1, [{"function": {"name": "f", "arguments": json.dumps({"mode": "train"})}}]))
        self.assertEqual(asyncio.run(structured_call(gw, [], SCHEMA, "f", REQ, CTX, usage())), {"mode": "train"})
        with self.assertRaises(TaskError) as cm:
            asyncio.run(request_model(MockGateway(ModelReply("x", 1, 999)), ModelRequest([], {}, 10), REQ, CTX, usage()))
        self.assertEqual(cm.exception.code, "model_output")

    def test_timeout_and_budget(self):
        with self.assertRaises(TaskError) as cm:
            asyncio.run(request_model(MockGateway(delay=1), ModelRequest([], {}, 10), REQ, ExecutionContext(model_timeout=0.05), usage()))
        self.assertEqual(cm.exception.code, "model_timeout")
        u = usage() | {"model_calls": 3}
        with self.assertRaises(TaskError) as cm:
            asyncio.run(request_model(MockGateway(), ModelRequest([], {}, 10), REQ, CTX, u))
        self.assertEqual(cm.exception.code, "model_budget")

    def test_timeout_closes_connection_and_does_not_hang_exit(self):
        import socket
        import threading
        import time

        from quantum.gateway import OllamaGateway

        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        closed = threading.Event()

        def hang():  # accept, read the request, never answer; record when the client disconnects
            conn, _ = srv.accept()
            with conn:
                conn.settimeout(30)
                try:
                    while conn.recv(4096):
                        pass
                except OSError:
                    pass
                closed.set()

        threading.Thread(target=hang, daemon=True).start()
        gw = OllamaGateway(model="m", port=srv.getsockname()[1], timeout=300)
        start = time.perf_counter()
        with self.assertRaises(TaskError) as cm:
            asyncio.run(request_model(gw, ModelRequest([{"role": "user", "content": "x"}], {}, 10, "m"), REQ, ExecutionContext(model_timeout=1), usage()))
        self.assertEqual(cm.exception.code, "model_timeout")
        self.assertLess(time.perf_counter() - start, 10, "abandoned call must not hold the event loop's executor until the 300 s socket timeout")
        self.assertTrue(closed.wait(5), "the provider must see the client disconnect so it can stop generating")
        srv.close()

    def test_model_escalation_needs_grant(self):
        self.assertEqual(choose_model(True, CTX)[0], "fast")
        granted = ExecutionContext(model="fast", reasoning_model="smart", permissions=frozenset({"deep_reasoning"}))
        self.assertEqual(choose_model(True, granted)[0], "smart")


if __name__ == "__main__":
    unittest.main()
