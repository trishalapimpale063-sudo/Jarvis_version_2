import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from forge import ExecutionContext, execute_task
from forge.contracts import REGISTRY
from forge.gateway import MockGateway, ModelReply, ModelRequest, OpenAICompatibleGateway
from forge.isolation import DockerUnittest
from forge.patching import proposal
from forge.schemas import TaskError
from forge.workspace import Workspace


class ExtraBoundaries(unittest.IsolatedAsyncioTestCase):
    async def test_standalone_payload_and_usage(self):
        gateway = OpenAICompatibleGateway(
            base_url="http://127.0.0.1:20128/v1", model="fixture", api_key=""
        )
        gateway.http.request = AsyncMock(
            return_value={
                "choices": [{"message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 4},
            }
        )
        r = await gateway.complete(ModelRequest([], {"type": "object"}, 80))
        self.assertEqual((r.input_tokens, r.output_tokens), (11, 4))
        method, path, body = gateway.http.request.await_args.args
        self.assertEqual(
            (method, path, body["model"], body["max_completion_tokens"]),
            ("POST", "/chat/completions", "fixture", 80),
        )
        with self.assertRaises(ValueError):
            OpenAICompatibleGateway(base_url="http://example.com/v1", allow_remote=True)
        with self.assertRaises(ValueError):
            OpenAICompatibleGateway(base_url="https://example.com/v1")

    async def test_model_generates_targeted_general_feature(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "status.ts"
            p.write_text('export const status = "loading";\n')
            edit = {"path": "status.ts", "old": '"loading"', "new": '"ready"'}
            reply = ModelReply(
                "",
                tool_calls=[
                    {
                        "function": {
                            "name": "submit_review",
                            "arguments": json.dumps(
                                {"advice": "Update the exported initial state.", "edit": edit}
                            ),
                        }
                    }
                ],
            )
            host = ExecutionContext(
                workspace=tmp,
                mode="propose",
                allowed_tools=frozenset(REGISTRY),
                permissions=frozenset({"model_use", "file_read"}),
            )
            req = {
                "protocol_version": "1.0",
                "task_id": "ui",
                "agent_id": "forge",
                "query": "Change initial state",
                "objective": "Change the initial state to ready",
                "allowed_tools": list(REGISTRY),
                "context": {"use_model": True, "model_path": "status.ts"},
            }
            r = await execute_task(req, host, MockGateway(reply))
            self.assertEqual(r.status, "completed", r.to_dict())
            self.assertTrue(r.requires_confirmation)
            self.assertEqual(r.findings[-1]["data"]["patches"][0]["edit"], edit)
            self.assertIn("loading", p.read_text())

    @unittest.skipUnless(os.name == "nt", "Windows junction fixture")
    async def test_runtime_rejects_junction(self):
        import _winapi

        with tempfile.TemporaryDirectory() as t:
            home = Path(t)
            project = home / "project"
            project.mkdir()
            external = home / "outside"
            external.mkdir()
            (external / "file.py").write_text("a=2")
            j = project / "linked"
            _winapi.CreateJunction(str(external), str(j))
            try:
                ws = Workspace(project)
                with self.assertRaises(TaskError):
                    ws.source("linked/file.py")
                self.assertEqual(list(ws.walk()), [])
            finally:
                os.rmdir(j)

    async def test_syntax_and_blanks_cannot_be_applied(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.py"
            p.write_text("v=1\n")
            for replacement in ["", "def ("]:
                with self.assertRaises((TaskError, SyntaxError)):
                    proposal(Workspace(tmp), {"path": "x.py", "old": "v=1", "new": replacement})

    async def test_docker_requires_pinned_image(self):
        with self.assertRaises(ValueError):
            DockerUnittest("python:latest")
