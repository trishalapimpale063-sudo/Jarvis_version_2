"""Differential contract tests against actual neighboring installations, loaded read-only."""

import asyncio
import dataclasses
import importlib.util
import json
import os
import sys
import types
import unittest
from pathlib import Path

from chronos import execute_task, schemas
from chronos.registry import TOOLS
from tests.test_agent import request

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
    "sentinel": "SENTINEL",
}


def reference(name, module):
    path = Path(os.environ.get("CHRONOS_REFERENCE_ROOT", ROOT.parent)) / PEERS[name] / name
    source = path.joinpath(*module.split(".")).with_suffix(".py")
    if not source.is_file():
        raise unittest.SkipTest(f"Missing peer {name}.")
    sys.dont_write_bytecode = True
    prefix = "_chronos_reference_" + name
    for mod, base in ((prefix, path), (prefix + ".tools", path / "tools")):
        if mod not in sys.modules:
            namespace = types.ModuleType(mod)
            namespace.__path__ = [str(base)]
            sys.modules[mod] = namespace
    key = prefix + "." + module
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, source)
        m = importlib.util.module_from_spec(spec)
        sys.modules[key] = m
        spec.loader.exec_module(m)
    return sys.modules[key]


def parsed(cls, raw):
    try:
        out = dataclasses.asdict(cls.parse(raw))
        del out["agent_id"]
        return out
    except sys.modules[cls.__module__].TaskError as exc:
        return str(exc.status), exc.code


class ProtocolTests(unittest.TestCase):
    def test_nine_reference_contracts(self):
        manifest = json.loads((ROOT / "agent.json").read_text())
        self.assertEqual(manifest, json.loads((ROOT / "chronos" / "agent.json").read_text()))
        self.assertEqual(set(manifest["available_tools"]), set(TOOLS))
        for name in PEERS:
            with self.subTest(peer=name):
                peer = reference(name, "schemas")
                self.assertEqual(list(peer.Status), list(schemas.Status))
                self.assertEqual(
                    [f.name for f in dataclasses.fields(peer.TaskRequest)],
                    [f.name for f in dataclasses.fields(schemas.TaskRequest)],
                )
                self.assertEqual(
                    peer.AgentResult("x").to_dict() | {"agent_id": "chronos"},
                    schemas.AgentResult("x").to_dict(),
                )
                raw = dataclasses.asdict(request())
                for delta in (
                    {},
                    {"extra": 3},
                    {"constraints": [1]},
                    {"protocol_version": "2"},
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
                        parsed(schemas.TaskRequest, raw | delta),
                        parsed(peer.TaskRequest, raw | {"agent_id": name} | delta),
                    )
                req = peer.TaskRequest(**raw)
                ctx = peer.ExecutionContext(allowed_tools=frozenset(req.allowed_tools))
                wire = json.loads(
                    json.dumps(asyncio.run(execute_task(req, ctx)).to_dict(), allow_nan=False)
                )
                self.assertEqual(wire["status"], "completed", wire["errors"])
                self.assertEqual(peer.AgentResult(**wire).to_dict(), wire)
                self.assertEqual(
                    list(manifest),
                    list(
                        json.loads(
                            (Path(peer.__file__).parents[1] / "agent.json").read_text(encoding="utf8")
                        )
                    ),
                )

    def test_reference_nested_and_gateway(self):
        if not importlib.util.find_spec("jsonschema"):
            self.skipTest("Optional contract-tests dependency missing.")
        atlas = reference("atlas", "tools.contracts")
        titan = reference("titan", "tools.contracts")
        g = reference("atlas", "gateway")
        s = reference("atlas", "schemas")
        req = request(use_model=True)
        ctx = s.ExecutionContext(
            allowed_tools=frozenset(req.allowed_tools), permissions=frozenset({"model_use"})
        )
        from chronos.consult import ITEM
        from chronos.planning import propose

        ts = propose("Create an app", "demo").document()["tasks"]
        reply = g.ModelReply(
            json.dumps({"tasks": [{k: t[k] for k in ITEM["required"]} for t in ts]}), 13, 8
        )
        result = asyncio.run(execute_task(req, ctx, g.MockGateway(reply)))
        self.assertEqual(result.status, "completed")
        self.assertEqual((result.usage["input_tokens"], result.usage["output_tokens"]), (13, 8))
        atlas.check_schema(
            {k: getattr(result, k) for k in atlas.OUTPUT["properties"]}, atlas.OUTPUT, output=True
        )
        for step in result.suggested_next_steps:
            titan.check_schema(step, titan.NEXT_STEP, output=True)
