"""Import the actual peer reference modules read-only without starting any agent application."""

import asyncio
import dataclasses
import importlib.util
import json
import os
import sys
import types
import unittest
from pathlib import Path

from sentinel import execute_task, schemas
from sentinel.evaluation import request
from sentinel.registry import REGISTRY

ROOT = Path(__file__).resolve().parents[1]
PEERS = {
    "atlas": "ALTAS",
    "titan": "TITAN",
    "forge": "FORGE",
    "oracle": "ORACLE",
    "nexus": "NEXUS",
    "athena": "ATHENA",
    "quantum": "QUANTUM",
    "muse": "MUSE",
}


def reference(agent, module):
    parent = Path(os.getenv("SENTINEL_REFERENCE_ROOT", ROOT.parent))
    folder = parent / PEERS[agent] / agent if agent in PEERS else parent / "Jarvis_Upgraded" / "core"
    path = folder / (module.replace(".", "/") + ".py")
    if not path.is_file():
        raise unittest.SkipTest("Reference not installed: " + str(path))
    sys.dont_write_bytecode = True
    prefix = "_sentinel_reference_" + agent
    for key, base in ((prefix, folder), (prefix + ".tools", folder / "tools")):
        if key not in sys.modules:
            m = types.ModuleType(key)
            m.__path__ = [str(base)]
            sys.modules[key] = m
    key = prefix + "." + module
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, path)
        m = importlib.util.module_from_spec(spec)
        sys.modules[key] = m
        spec.loader.exec_module(m)
    return sys.modules[key]


def parse_outcome(cls, raw):
    try:
        data = dataclasses.asdict(cls.parse(raw))
        data.pop("agent_id")
        return data
    except Exception as error:
        return error.code, str(error.status)


class ReferenceTests(unittest.TestCase):
    def test_peer_requests_results_manifests_and_status(self):
        manifest = json.loads((ROOT / "agent.json").read_text())
        self.assertEqual(manifest, json.loads((ROOT / "sentinel" / "agent.json").read_text()))
        self.assertEqual(set(manifest["available_tools"]), set(REGISTRY))
        for name in PEERS:
            with self.subTest(peer=name):
                peer = reference(name, "schemas")
                self.assertEqual(list(peer.Status), list(schemas.Status))
                self.assertEqual(
                    [f.name for f in dataclasses.fields(peer.TaskRequest)],
                    [f.name for f in dataclasses.fields(schemas.TaskRequest)],
                )
                self.assertEqual(
                    peer.AgentResult("t").to_dict() | {"agent_id": "sentinel"},
                    schemas.AgentResult("t").to_dict(),
                )
                raw = dataclasses.asdict(request("secrets"))
                for delta in (
                    {},
                    {"bad": 3},
                    {"constraints": [1]},
                    {"protocol_version": "2.0"},
                    {"task_id": "../a"},
                    {"deadline_seconds": 0},
                    {"max_model_calls": False},
                    {"max_output_tokens": 65537},
                    {"context": []},
                    {"allowed_tools": [""]},
                    {"query": ""},
                    {"max_output_tokens": 0},
                ):
                    self.assertEqual(
                        parse_outcome(schemas.TaskRequest, raw | delta),
                        parse_outcome(peer.TaskRequest, raw | {"agent_id": name} | delta),
                    )
                host = peer.ExecutionContext(
                    allowed_tools=frozenset({"secrets"}),
                    permissions=frozenset({"file_read"}),
                    files={"app.py": b'api_key = "synthetic-only"'},
                )
                result = asyncio.run(execute_task(peer.TaskRequest(**raw), host))
                self.assertEqual(result.status, "completed", result.errors)
                wire = json.loads(json.dumps(result.to_dict(), allow_nan=False))
                self.assertEqual(peer.AgentResult(**wire).to_dict(), wire)
                self.assertEqual(
                    list(manifest),
                    list(
                        json.loads(
                            (Path(peer.__file__).parents[1] / "agent.json").read_text(encoding="utf-8")
                        )
                    ),
                )

    def test_actual_nested_validators_and_gateway(self):
        if importlib.util.find_spec("jsonschema") is None:
            self.skipTest("Install the contract-tests extra to run actual nested validators.")
        atlas = reference("atlas", "tools.contracts")
        titan = reference("titan", "tools.contracts")
        g = reference("atlas", "gateway")
        s = reference("atlas", "schemas")
        req = request(
            "audit", context={"mode": "audit", "use_model": True}, allowed_tools=["audit", "model_consult"]
        )
        ctx = s.ExecutionContext(
            allowed_tools=frozenset(req.allowed_tools),
            permissions=frozenset({"file_read", "model_use"}),
            files={"app.py": b'api_key = "synthetic-only"'},
        )
        result = asyncio.run(
            execute_task(req, ctx, g.MockGateway(g.ModelReply('{"priority":"SEC-LITERAL"}', 13, 8)))
        )
        self.assertEqual(result.status, "completed", result.errors)
        self.assertEqual((result.usage["input_tokens"], result.usage["output_tokens"]), (13, 8))
        atlas.check_schema(
            {k: getattr(result, k) for k in atlas.OUTPUT["properties"]}, atlas.OUTPUT, output=True
        )
        for step in result.suggested_next_steps:
            titan.check_schema(step, titan.NEXT_STEP, output=True)

    def test_desktop_gate_requires_native_confirmation(self):
        from sentinel.policy import (
            Action,
            Authority,
            Decision,
            Grant,
            argument_digest,
            desktop_decision,
        )

        native = reference("desktop", "permissions")
        args = {"recipient": "synthetic", "text": "sandbox message"}
        act = Action(
            "forge", "fixture-task", "send_email", "send", "synthetic-recipient", argument_digest(args)
        )
        ctx = Authority(
            "forge", act.task, frozenset({act.tool}), frozenset({"send"}), (Grant(act, "send"),)
        )
        self.assertEqual(desktop_decision(act, ctx, native.classify, args), Decision.CONFIRM)
        confirmed = dataclasses.replace(ctx, confirmations=frozenset({act}))
        self.assertEqual(desktop_decision(act, confirmed, native.classify, args), Decision.ALLOW)
        self.assertEqual(
            desktop_decision(act, confirmed, native.classify, args | {"text": "changed"}), Decision.DENY
        )
