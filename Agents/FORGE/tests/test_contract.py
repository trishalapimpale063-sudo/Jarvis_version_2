"""Differential contract checks. References are explicit, trusted development inputs."""

import asyncio
import dataclasses
import importlib.util
import json
import os
import sys
import types
import unittest
from pathlib import Path

from forge import ExecutionContext, TaskRequest, execute_task
from forge.gateway import ModelReply, ModelRequest
from forge.schemas import AgentResult, Status, strict_json


def load_ref(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def request(agent="forge", **fields):
    r = dict(
        protocol_version="1.0",
        task_id="contract-1",
        agent_id=agent,
        query="Find testing references",
        objective="Find testing references",
        allowed_tools=["knowledge"],
    )
    return r | fields


class Protocol(unittest.TestCase):
    def test_strict_json(self):
        for text in ('{"a":0,"a":1}', "NaN", "Infinity"):
            with self.assertRaises(ValueError):
                strict_json(text)

    def test_invalid_request_is_structured(self):
        for kwargs in (
            {"unknown": 1},
            {"deadline_seconds": True},
            {"max_model_calls": -1},
            {"task_id": "../x"},
            {"allowed_tools": ["?"]},
            {"context": []},
            {"protocol_version": "2"},
        ):
            with self.subTest(kwargs=kwargs):
                result = asyncio.run(execute_task(request(**kwargs), ExecutionContext(), None))
                self.assertEqual(result.status, "failed")
                json.dumps(result.to_dict(), allow_nan=False)

    def check_reference(self, agent, folder):
        if not folder:
            self.skipTest(
                f"Set FORGE_{agent.upper()}_REFERENCE to the trusted reference package directory."
            )
        folder = Path(folder)
        mod = load_ref(folder / "schemas.py", "_forge_reference_" + agent)
        self.assertEqual(
            [f.name for f in dataclasses.fields(mod.TaskRequest)],
            [f.name for f in dataclasses.fields(TaskRequest)],
        )
        self.assertEqual(set(mod.Status), set(Status))
        expected = mod.AgentResult("t").to_dict()
        actual = AgentResult("t").to_dict()
        self.assertEqual(expected | {"agent_id": "forge"}, actual)
        self.assertEqual(list(expected), list(actual))
        mutations = [
            {},
            {"deadline_seconds": 0.01},
            {"max_output_tokens": 0},
            {"max_model_calls": 100},
            {"deadline_seconds": 3600},
            {"query": ""},
            {"context": []},
            {"objective": "a" * 8001},
            {"task_id": "../x"},
            {"unknown": 1},
            {"deadline_seconds": False},
            {"protocol_version": "9"},
            {"max_model_calls": 101},
            {"allowed_tools": [""]},
            {"max_output_tokens": 65537},
            {"constraints": [1]},
            {"task_id": "z" * 97},
            {"query": "a" * 8000},
        ]
        for delta in mutations:
            with self.subTest(agent=agent, delta=list(delta)):

                def parsed(cls, raw):
                    try:
                        return ("accepted", dataclasses.asdict(cls.parse(raw)) | {"agent_id": "*"})
                    except Exception as error:
                        return ("rejected", error.code, str(error.status))

                self.assertEqual(
                    parsed(TaskRequest, request(**delta)),
                    parsed(mod.TaskRequest, request(agent, **delta)),
                )
        host = mod.ExecutionContext(
            allowed_tools=frozenset({"knowledge"}), permissions=frozenset({"knowledge_read"})
        )
        foreign = mod.TaskRequest(
            **request(context={"steps": [{"tool": "knowledge", "inputs": {"query": "testing"}}]})
        )
        r = asyncio.run(execute_task(foreign, host, None))
        self.assertEqual(r.status, "completed", r.to_dict())
        decoded = json.loads(json.dumps(r.to_dict(), allow_nan=False))
        self.assertEqual(mod.AgentResult(**decoded).to_dict(), decoded)

    def test_atlas_reference(self):
        self.check_reference("atlas", os.getenv("FORGE_ATLAS_REFERENCE"))

    def test_titan_reference(self):
        self.check_reference("titan", os.getenv("FORGE_TITAN_REFERENCE"))

    def test_atlas_gateway_fixture(self):
        folder = os.getenv("FORGE_ATLAS_REFERENCE")
        if not folder:
            self.skipTest("Set FORGE_ATLAS_REFERENCE.")
        pkg = types.ModuleType("_forge_atlas")
        pkg.__path__ = [folder]
        sys.modules[pkg.__name__] = pkg
        mod = load_ref(Path(folder) / "gateway.py", pkg.__name__ + ".gateway")
        for a, b in [(mod.ModelReply, ModelReply), (mod.ModelRequest, ModelRequest)]:
            self.assertEqual(
                [f.name for f in dataclasses.fields(a)], [f.name for f in dataclasses.fields(b)]
            )
        reply = mod.ModelReply('{"advice":"Test the boundary.","edit":null}', 13, 8)
        host = ExecutionContext(
            allowed_tools=frozenset({"knowledge"}),
            permissions=frozenset({"knowledge_read", "model_use"}),
        )
        req = request(context={"use_model": True, "steps": [{"tool": "knowledge", "inputs": {}}]})
        r = asyncio.run(execute_task(req, host, mod.MockGateway(reply)))
        self.assertEqual(
            (r.status, r.usage["model_calls"], r.usage["input_tokens"], r.usage["output_tokens"]),
            ("completed", 1, 13, 8),
        )
