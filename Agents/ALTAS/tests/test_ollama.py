import json
import unittest
from importlib.util import find_spec

from atlas.gateway import ModelRequest, OllamaGateway, RateLimited


@unittest.skipUnless(find_spec("httpx"), "ollama extra required")
class OllamaTransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_wire_payload_streaming_and_usage(self):
        import httpx

        calls = []

        def fixture(request):
            if request.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "fixture"}]})
            body = json.loads(request.content)
            calls.append(body)
            reply = {"message": {"content": '{"ids":["a"]}'}, "prompt_eval_count": 10, "eval_count": 3}
            if body["stream"]:
                return httpx.Response(200, text=json.dumps(reply) + "\n")
            return httpx.Response(200, json=reply)

        class LocalFixture(OllamaGateway):
            def client(self):
                return httpx.AsyncClient(
                    transport=httpx.MockTransport(fixture), base_url="http://127.0.0.1"
                )

        gateway = LocalFixture("fixture")
        req = ModelRequest(
            [{"role": "user", "content": "Select evidence"}],
            {"type": "object"},
            30,
            tools=({"type": "function"},),
        )
        self.assertTrue((await gateway.diagnostics())["model_available"])
        self.assertEqual((await gateway.complete(req)).output_tokens, 3)
        chunks = [piece async for piece in gateway.stream(req)]
        self.assertEqual(chunks[0].input_tokens, 10)
        self.assertEqual([c["stream"] for c in calls], [False, True])
        self.assertEqual(calls[0]["options"]["num_predict"], 30)
        self.assertEqual(calls[0]["model"], "fixture")
        self.assertEqual(calls[0]["format"], req.schema)
        with self.assertRaises(RateLimited):
            gateway.check(httpx.Response(429, headers={"Retry-After": "1"}))
