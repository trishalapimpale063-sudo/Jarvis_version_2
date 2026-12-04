"""Differential tests load installed peers with bytecode writes disabled and no application startup."""

import asyncio
import dataclasses
import importlib.util
import json
import os
import sys
import types
import unittest
from pathlib import Path

from muse import execute_task, schemas
from muse.evaluation import host, request
from muse.experience import hub
from muse.registry import REGISTRY

ROOT = Path(__file__).resolve().parents[1]
PEERS = {
    "atlas": "ALTAS",
    "titan": "TITAN",
    "forge": "FORGE",
    "oracle": "ORACLE",
    "nexus": "NEXUS",
    "athena": "ATHENA",
    "quantum": "QUANTUM",
}


def reference(peer, module):
    sys.dont_write_bytecode = True
    root = (
        Path(os.getenv(f"MUSE_{peer.upper()}_REFERENCE", ROOT.parent / PEERS[peer] / peer))
        if peer in PEERS
        else Path(os.getenv("MUSE_HUB_REFERENCE", ROOT.parent / "Jarvis_Upgraded" / "ultimate"))
    )
    path = root / (module.replace(".", "/") + ".py")
    if not path.is_file():
        raise unittest.SkipTest(f"Missing peer reference: {path}")
    prefix = "_muse_reference_" + peer
    for pkg, folder in ((prefix, root), (prefix + ".tools", root / "tools")):
        if pkg not in sys.modules:
            obj = types.ModuleType(pkg)
            obj.__path__ = [str(folder)]
            sys.modules[pkg] = obj
    key = prefix + "." + module
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, path)
        m = importlib.util.module_from_spec(spec)
        sys.modules[key] = m
        spec.loader.exec_module(m)
    return sys.modules[key]


def outcome(cls, raw):
    try:
        return ("ok", dataclasses.asdict(cls.parse(raw)) | {"agent_id": "*"})
    except Exception as exc:
        return (exc.code, str(exc.status))


class ProtocolTests(unittest.TestCase):
    def test_seven_peer_envelopes_and_validation(self):
        for peer in PEERS:
            with self.subTest(peer=peer):
                p = reference(peer, "schemas")
                self.assertEqual(
                    [(s.name, s.value) for s in p.Status], [(s.name, s.value) for s in schemas.Status]
                )
                self.assertEqual(
                    [f.name for f in dataclasses.fields(p.TaskRequest)],
                    [f.name for f in dataclasses.fields(schemas.TaskRequest)],
                )
                self.assertEqual(
                    p.AgentResult("t").to_dict() | {"agent_id": "muse"}, schemas.AgentResult("t").to_dict()
                )
                raw = request({"mode": "website"})
                for delta in (
                    {},
                    {"unknown": 1},
                    {"deadline_seconds": 0},
                    {"max_output_tokens": 0},
                    {"max_output_tokens": 65537},
                    {"task_id": "../a"},
                    {"max_model_calls": True},
                    {"query": ""},
                    {"constraints": [1]},
                    {"context": []},
                    {"protocol_version": "2.0"},
                    {"allowed_tools": [""]},
                ):
                    self.assertEqual(
                        outcome(schemas.TaskRequest, raw | delta),
                        outcome(p.TaskRequest, raw | {"agent_id": peer} | delta),
                    )
                req = p.TaskRequest(**raw)
                r = asyncio.run(
                    execute_task(req, p.ExecutionContext(allowed_tools=frozenset(REGISTRY)), None)
                )
                self.assertEqual(r.status, "completed", r.errors)
                data = json.loads(json.dumps(r.to_dict(), allow_nan=False))
                self.assertEqual(p.AgentResult(**data).to_dict(), data)
                manifest = json.loads((ROOT / "agent.json").read_text())
                peerfile = Path(p.__file__).parent.parent / "agent.json"
                self.assertEqual(list(manifest), list(json.loads(peerfile.read_text(encoding="utf8"))))

    def test_actual_atlas_validator_and_titan_next_steps(self):
        ac = reference("atlas", "tools.contracts")
        tc = reference("titan", "tools.contracts")
        for mode in ("website", "app", "branding", "motion", "3d", "presentation", "dashboard", "visual-hub"):
            r = asyncio.run(execute_task(request({"mode": mode}), host(), None))
            self.assertEqual(r.status, "completed")
            ac.check_schema({k: getattr(r, k) for k in ac.OUTPUT["properties"]}, ac.OUTPUT, output=True)
            for step in r.suggested_next_steps:
                tc.check_schema(step, tc.NEXT_STEP, output=True)

    def test_peer_gateway(self):
        ag = reference("atlas", "gateway")
        reply = ag.ModelReply(
            json.dumps(
                {
                    "concept": "Gallery",
                    "composition": "Pair a caption with each work.",
                    "tradeoff": "Fewer works per screen.",
                }
            ),
            13,
            8,
        )
        r = asyncio.run(
            execute_task(
                request({"mode": "website", "use_model": True}),
                host(permissions={"model_use"}),
                ag.MockGateway(reply),
            )
        )
        self.assertEqual(
            (r.status, r.usage["model_calls"], r.usage["input_tokens"], r.usage["output_tokens"]),
            ("completed", 1, 13, 8),
        )

    def test_actual_hub_parser(self):
        real = reference("hub", "visual_spec").Visual
        for doc in (
            {"kind": "chart", "title": "Change", "labels": ["A", "B"], "values": [-2, 5]},
            {"kind": "map", "title": "Plan", "labels": ["A", "B"], "links": [[0, 1]]},
            {"kind": "flowchart", "title": "Plan", "labels": ["A", "B"], "links": [[0, 1]]},
        ):
            out = asyncio.run(execute_task(request({"mode": "visual-hub", "visual": doc}), host()))
            actual = out.calculations[0]["inputs"]["visual_hub"]["document"]
            self.assertEqual(real.parse(json.dumps(actual)).title, doc["title"])
        for invalid in (
            dict(kind="chart", title="Q", labels=["a"], values=[]),
            dict(kind="map", title="T", labels=["a"], links=[[0, 0]]),
            dict(kind="map", title="T", labels=["a"], url="local"),
        ):
            with self.assertRaises(ValueError):
                real.parse(json.dumps(invalid))
            with self.assertRaises(ValueError):
                hub(invalid)
