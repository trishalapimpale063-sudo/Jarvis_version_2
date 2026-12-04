import asyncio
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from muse import execute_task
from muse.evaluation import host, request
from muse.gateway import OpenAICompatibleGateway


class CompatibleEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_compatible_transport(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(data)
                result = {
                    "concept": "Guided collection",
                    "composition": "Place exhibit descriptions beside each work.",
                    "tradeoff": "Test caption length.",
                }
                reply = {
                    "choices": [{"message": {"content": json.dumps(result)}}],
                    "usage": {"prompt_tokens": 23, "completion_tokens": 16},
                }
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(reply).encode())

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            gw = OpenAICompatibleGateway(
                base_url=f"http://127.0.0.1:{server.server_port}/v1", model="fixture"
            )
            out = await execute_task(
                request({"mode": "website", "use_model": True}), host(permissions={"model_use"}), gw
            )
            self.assertEqual(out.status, "completed", out.errors)
            self.assertEqual((out.usage["input_tokens"], out.usage["output_tokens"]), (23, 16))
            self.assertEqual(requests[0]["model"], "fixture")
            self.assertEqual(requests[0]["response_format"]["type"], "json_schema")
        finally:
            await asyncio.to_thread(server.shutdown)
            server.server_close()
            thread.join()

    def test_remote_needs_explicit_configuration(self):
        with self.assertRaises(ValueError):
            OpenAICompatibleGateway(base_url="https://example.com")
        with self.assertRaises(ValueError):
            OpenAICompatibleGateway(base_url="http://example.com", allow_remote=True)
