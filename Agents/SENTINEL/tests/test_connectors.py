import asyncio
import json
import unittest
from dataclasses import replace

from sentinel import execute_task
from sentinel.evaluation import fixture, host, request
from sentinel.gateway import OpenAICompatibleGateway, RateLimited
from sentinel.reporting import assessment


class ConnectorTests(unittest.IsolatedAsyncioTestCase):
    async def test_standalone_transport_through_cli_compatible_endpoint(self):
        captured = []

        async def serve(reader, writer):
            try:
                head = await reader.readuntil(b"\r\n\r\n")
                headers = head.decode("ascii").splitlines()
                length = int(
                    next(h.split(":", 1)[1] for h in headers if h.lower().startswith("content-length:"))
                )
                payload = json.loads(await reader.readexactly(length))
                captured.append((headers[0], payload))
                body = json.dumps(
                    {
                        "choices": [{"message": {"content": '{"priority":"SEC-LITERAL"}'}}],
                        "usage": {"prompt_tokens": 15, "completion_tokens": 8},
                    }
                ).encode()
                writer.write(
                    f"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
                    + body
                )
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        async with server:
            port = server.sockets[0].getsockname()[1]
            gateway = OpenAICompatibleGateway(
                f"http://127.0.0.1:{port}/v1", model="fixture", api_key="", timeout=2
            )
            req = request(
                "secrets",
                context={"mode": "secrets", "use_model": True},
                allowed_tools=["secrets", "model_consult"],
            )
            ctx = host(
                "secrets",
                {"app.py": fixture("exposure/app.py")},
                allowed_tools=frozenset(req.allowed_tools),
                permissions={"file_read", "model_use"},
            )
            result = await execute_task(req, ctx, gateway)
        self.assertEqual(result.status, "completed", result.errors)
        self.assertEqual(captured[0][0], "POST /v1/chat/completions HTTP/1.1")
        self.assertNotIn("sentinel-fixture-only", repr(captured))
        self.assertEqual(captured[0][1]["model"], "fixture")
        self.assertIn("response_format", captured[0][1])
        self.assertEqual(result.usage["input_tokens"], 15)

    async def test_untrusted_provider_data_is_projected(self):
        class Provider:
            async def query(self, coordinate):
                return {
                    "status": "QUERIED",
                    "extra": "KEEP-PRIVATE",
                    "records": [
                        {
                            "id": "CVE-2025-12345",
                            "source": "KEEP-PRIVATE",
                            "note": "KEEP-PRIVATE",
                            "ranges": [[{"fixed": "KEEP-PRIVATE", "secret": "KEEP-PRIVATE"}]],
                            "severity": [{"vector": "CVSS:3.1/AV:N/AC:L", "secret": "KEEP-PRIVATE"}],
                        }
                    ],
                }

        class Limited:
            async def query(self, coordinate):
                raise RateLimited(0)

        req = request(
            "dependencies",
            context={"mode": "dependencies", "live_advisories": True},
            allowed_tools=["dependencies", "advisory_lookup"],
        )
        ctx = host(
            "dependencies",
            {"requirements.txt": fixture("dependencies/requirements.txt")},
            allowed_tools=frozenset(req.allowed_tools),
            permissions={"file_read", "advisory_lookup"},
            advisory_provider=Provider(),
        )
        r = await execute_task(req, ctx)
        self.assertNotIn("KEEP-PRIVATE", json.dumps(r.to_dict()))
        live = assessment(r)["inventory"][0]["live_advisories"]
        self.assertEqual(live["records"][0]["severity"][0]["version"], "3.1")
        self.assertEqual(r.status, "completed")
        limited = await execute_task(req, replace(ctx, advisory_provider=Limited()))
        self.assertEqual(limited.status, "partial")
        self.assertEqual(assessment(limited)["inventory"][0]["live_advisories"]["status"], "RATE_LIMITED")

    async def test_python_route_guards_and_sanitized_errors(self):
        text = b"""@app.get('/admin/profile')
def profile():
    try:
        return service.profile()
    except ValueError as err:
        return str(err)
"""
        r = await execute_task(request("audit"), host("audit", {"app.py": text}))
        self.assertEqual({i["rule"] for i in assessment(r)["issues"]}, {"ACL-ROUTE", "API-ERROR"})
        safe = b"@admin_required\n" + text
        r = await execute_task(request("authorization"), host("authorization", {"app.py": safe}))
        self.assertEqual(r.findings, [])
        self.assertTrue(assessment(r)["controls"])

    async def test_partial_keeps_secret_when_json_invalid(self):
        r = await execute_task(
            request("audit"), host("audit", {"private.json": b'{"broken":\n"password": "test-only-secret"'})
        )
        self.assertEqual(r.status, "partial")
        self.assertTrue(r.findings)
        self.assertNotIn("test-only-secret", json.dumps(r.to_dict()))
