"""Load the real peer modules without writing bytecode to sibling projects."""

import asyncio
import dataclasses
import importlib.util
import json
import os
from pathlib import Path
import sys
import types
import unittest
from athena import execute_task, schemas as ours
from athena import gateway
from athena.registry import REGISTRY

ROOT = Path(__file__).resolve().parents[1]
PEERS = {"atlas": "ALTAS", "titan": "TITAN", "forge": "FORGE", "oracle": "ORACLE", "nexus": "NEXUS"}


def load(agent, mod):
    root = Path(os.getenv("ATHENA_" + agent.upper() + "_REFERENCE", ROOT.parent / PEERS[agent])) / agent
    path = root / (mod.replace(".", "/") + ".py")
    if not path.exists():
        raise unittest.SkipTest("Missing read-only reference " + str(path))
    ns = "_athena_reference_" + agent
    for name, folder in ((ns, root), (ns + ".tools", root / "tools")):
        if name not in sys.modules:
            pkg = types.ModuleType(name)
            pkg.__path__ = [str(folder)]
            sys.modules[name] = pkg
    name = ns + "." + mod
    if name not in sys.modules:
        old = sys.dont_write_bytecode
        try:
            sys.dont_write_bytecode = True
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
        finally:
            sys.dont_write_bytecode = old
    return sys.modules[name]


def req(agent="athena", **kwargs):
    return (
        dict(
            protocol_version="1.0",
            task_id="roundtrip",
            agent_id=agent,
            query="Explain torque",
            objective="Teach torque",
            allowed_tools=["teach"],
        )
        | kwargs
    )


def signature(cls):
    return [(f.name, str(f.type)) for f in dataclasses.fields(cls)]


class ProtocolTests(unittest.TestCase):
    def verify_peer(self, name):
        peer = load(name, "schemas")
        self.assertEqual(signature(peer.TaskRequest), signature(ours.TaskRequest))
        self.assertEqual(signature(peer.AgentResult), signature(ours.AgentResult))
        self.assertEqual(list(ours.Status), list(peer.Status))
        self.assertEqual(
            ours.AgentResult("x").to_dict() | {"agent_id": name}, peer.AgentResult("x").to_dict()
        )
        for mutation in (
            {},
            {"deadline_seconds": 0},
            {"max_model_calls": 100},
            {"max_model_calls": 101},
            {"query": ""},
            {"constraints": [1]},
            {"context": []},
            {"unknown": 1},
            {"protocol_version": "2"},
            {"max_output_tokens": 65537},
            {"task_id": "../x"},
        ):

            def parse(cls, raw):
                try:
                    return dataclasses.asdict(cls.parse(raw)) | {"agent_id": None}
                except Exception as e:
                    return e.code, str(e.status)

            self.assertEqual(
                parse(peer.TaskRequest, req(name, **mutation)), parse(ours.TaskRequest, req(**mutation))
            )
        result = asyncio.run(
            execute_task(peer.TaskRequest(**req()), peer.ExecutionContext(allowed_tools={"teach"}))
        )
        self.assertEqual(result.status, "completed", result.errors)
        wire = json.loads(json.dumps(result.to_dict(), allow_nan=False))
        self.assertEqual(peer.AgentResult(**wire).to_dict(), wire)
        mine = json.loads((ROOT / "agent.json").read_text("utf8"))
        theirs = json.loads(
            (
                Path(os.getenv("ATHENA_" + name.upper() + "_REFERENCE", ROOT.parent / PEERS[name]))
                / "agent.json"
            ).read_text("utf8")
        )
        self.assertEqual(list(mine), list(theirs))
        self.assertEqual(set(mine["available_tools"]), set(REGISTRY))

    def test_atlas(self):
        self.verify_peer("atlas")

    def test_titan(self):
        self.verify_peer("titan")

    def test_forge(self):
        self.verify_peer("forge")

    def test_oracle(self):
        self.verify_peer("oracle")

    def test_nexus(self):
        self.verify_peer("nexus")

    def test_nested_schema_and_gateway(self):
        peer = load("atlas", "tools.contracts")
        gw = load("atlas", "gateway")
        self.assertEqual(signature(gw.ModelRequest), signature(gateway.ModelRequest))
        model = gw.MockGateway(gw.ModelReply('{"topic":"ellipse","mode":"beginner"}', 13, 8))
        r = asyncio.run(
            execute_task(
                req(
                    query="Teach me using this fixture",
                    objective="Select a lesson",
                    context={"use_model": True},
                ),
                ours.ExecutionContext(allowed_tools={"teach"}, permissions={"model_use"}),
                model,
            )
        )
        self.assertEqual((r.status, r.usage["input_tokens"], r.usage["output_tokens"]), ("completed", 13, 8))
        d = r.to_dict()
        peer.check_schema({k: d[k] for k in peer.OUTPUT["properties"]}, peer.OUTPUT, output=True)
        self.assertEqual((ROOT / "agent.json").read_bytes(), (ROOT / "athena" / "agent.json").read_bytes())
