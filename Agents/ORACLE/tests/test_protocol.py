"""Against trusted sibling source trees. Keep Python bytecode outside every peer project."""

import asyncio
import dataclasses
import importlib.util
import json
import os
import sys
import types
import unittest
from pathlib import Path

from helpers import host, request
from oracle import AgentResult, TaskRequest, execute_task
from oracle.gateway import ModelRequest, ModelReply
from oracle.registry import REGISTRY
from oracle.schemas import Status, strict_json

ROOT = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def package(name, path):
    pkg = types.ModuleType(name)
    pkg.__path__ = [str(path)]
    sys.modules[name] = pkg


def reference(agent):
    directory = {"atlas": "ALTAS", "titan": "TITAN", "forge": "FORGE"}[agent]
    root = Path(
        os.getenv("ORACLE_" + agent.upper() + "_REFERENCE", ROOT.parent / directory)
    )
    if not (root / agent / "schemas.py").is_file():
        raise unittest.SkipTest(f"Optional {agent} reference absent.")
    sys.dont_write_bytecode = True
    name = "_oracle_ref_" + agent
    package(name, root / agent)
    return root, name, module(name + ".schemas", root / agent / "schemas.py")


def fields(cls):
    return [(f.name, str(f.type)) for f in dataclasses.fields(cls)]


class Protocol(unittest.TestCase):
    def check(self, agent):
        root, name, peer = reference(agent)
        self.assertEqual(fields(TaskRequest), fields(peer.TaskRequest))
        self.assertEqual(fields(AgentResult), fields(peer.AgentResult))
        self.assertEqual(
            [(s.name, s.value) for s in Status],
            [(s.name, s.value) for s in peer.Status],
        )
        local_defaults = AgentResult("test").to_dict()
        self.assertEqual(
            local_defaults, peer.AgentResult("test", agent_id="oracle").to_dict()
        )
        for variant in [
            {},
            {"deadline_seconds": 0},
            {"max_model_calls": True},
            {"max_model_calls": 0},
            {"allowed_tools": ["a b"]},
            {"protocol_version": "2"},
            {"objective": ""},
            {"task_id": "bad id"},
            {"extra": 1},
            {"max_output_tokens": 65537},
        ]:

            def parse(cls, identity):
                try:
                    return dataclasses.asdict(
                        cls.parse(request(agent_id=identity) | variant)
                    ) | {"agent_id": "normalized"}
                except Exception as exc:
                    return exc.code, str(exc.status)

            self.assertEqual(
                parse(TaskRequest, "oracle"), parse(peer.TaskRequest, agent)
            )
        req = peer.TaskRequest(
            **request(
                context={
                    "requesting_agent": agent,
                    "mode": "documents",
                    "claims": ["Orchid supports offline indexing."],
                }
            )
        )
        h = peer.ExecutionContext(
            allowed_tools=frozenset(REGISTRY),
            permissions=frozenset({"file_read"}),
            files={"release.txt": b"Orchid supports offline indexing."},
        )
        r = asyncio.run(execute_task(req, h))
        self.assertEqual(r.status, "completed", r.to_dict())
        data = strict_json(json.dumps(r.to_dict(), allow_nan=False))
        self.assertEqual(data, peer.AgentResult(**data).to_dict())
        self.assertEqual(list(data), list(peer.AgentResult("test").to_dict()))
        self.assertEqual(
            list(json.loads((root / "agent.json").read_text(encoding="utf8"))),
            list(json.loads((ROOT / "agent.json").read_text(encoding="utf8"))),
        )

    def check_gateway(self, agent):
        root, name, peer = reference(agent)
        gw = module(name + ".gateway", root / agent / "gateway.py")
        self.assertEqual(fields(ModelRequest), fields(gw.ModelRequest))
        self.assertEqual(fields(ModelReply), fields(gw.ModelReply))
        injected = gw.MockGateway(gw.ModelReply('{"queries":["Orchid source"]}', 12, 6))
        result = asyncio.run(
            execute_task(
                request(context={"use_model": True}),
                host(allow_query_export=True, permissions=frozenset({"model_use"})),
                injected,
            )
        )
        self.assertEqual(
            (
                result.usage["model_calls"],
                result.usage["input_tokens"],
                result.usage["output_tokens"],
            ),
            (1, 12, 6),
        )

    def test_gateways(self):
        for agent in ("atlas", "forge", "titan"):
            with self.subTest(agent=agent):
                if agent == "titan" and not importlib.util.find_spec("jsonschema"):
                    raise unittest.SkipTest(
                        "The TITAN gateway imports its optional jsonschema dependency."
                    )
                self.check_gateway(agent)

    def test_atlas(self):
        self.check("atlas")

    def test_titan(self):
        self.check("titan")

    def test_forge(self):
        self.check("forge")

    def test_peer_output_validator(self):
        if not importlib.util.find_spec("jsonschema"):
            self.skipTest(
                "Peer validator requires its optional test dependency jsonschema."
            )
        root, name, peer = reference("atlas")
        package(name + ".tools", root / "atlas" / "tools")
        contract = module(
            name + ".tools.contracts", root / "atlas" / "tools" / "contracts.py"
        )
        for claim in ["Orchid supports offline indexing.", "Orchid breaks stones."]:
            r = asyncio.run(
                execute_task(
                    request(context={"mode": "documents", "claims": [claim]}),
                    host(files={"record.txt": b"Orchid supports offline indexing."}),
                )
            )
            result = r.to_dict()
            bundle = {k: result[k] for k in contract.OUTPUT["properties"]}
            contract.check_schema(bundle, contract.OUTPUT, output=True)

    def test_manifest_and_strict_json(self):
        manifest = json.loads((ROOT / "agent.json").read_text(encoding="utf8"))
        self.assertEqual(
            (ROOT / "agent.json").read_bytes(),
            (ROOT / "oracle" / "agent.json").read_bytes(),
        )
        self.assertEqual(set(manifest["available_tools"]), set(REGISTRY))
        for bad in ['{"a":0,"a":1}', "Infinity", "NaN"]:
            with self.assertRaises(ValueError):
                strict_json(bad)
