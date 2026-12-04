"""Differential contract tests against the installed specialist references (read-only).

References default to the sibling projects (D:\\ALTAS\\atlas, D:\\TITAN\\titan, D:\\FORGE\\forge,
D:\\ORACLE\\oracle, D:\\NEXUS\\nexus, D:\\ATHENA\\athena) and can be overridden with
QUANTUM_<AGENT>_REFERENCE. Modules are loaded under private package names with bytecode writing
disabled, so the reference trees are never modified. A missing reference is reported as
skipped, never counted as a passed compatibility check.
"""

import asyncio
import dataclasses
import importlib.util
import json
import os
import sys
import types
import unittest
from pathlib import Path

from quantum import contracts as qc
from quantum import execute_task
from quantum import gateway as qgw
from quantum import schemas as qs
from quantum.registry import REGISTRY

from ..helpers import ROOT, csv_bytes, classification_frame

sys.dont_write_bytecode = True
DEFAULTS = {"atlas": ROOT.parent / "ALTAS" / "atlas", "titan": ROOT.parent / "TITAN" / "titan", "forge": ROOT.parent / "FORGE" / "forge", "oracle": ROOT.parent / "ORACLE" / "oracle",
            "nexus": ROOT.parent / "NEXUS" / "nexus", "athena": ROOT.parent / "ATHENA" / "athena"}
CONTRACT_MODULE = {"atlas": "tools.contracts", "titan": "tools.contracts", "nexus": "contracts"}


def folder(agent: str) -> Path | None:
    p = Path(os.environ.get(f"QUANTUM_{agent.upper()}_REFERENCE") or DEFAULTS[agent])
    return p if (p / "schemas.py").is_file() else None


def load(agent: str, modules: tuple[str, ...]) -> dict:
    base = folder(agent)
    if base is None:
        return {}
    pkg = f"_quantum_ref_{agent}"
    for name, path in ((pkg, base), (pkg + ".tools", base / "tools")):
        if name not in sys.modules:
            m = types.ModuleType(name)
            m.__path__ = [str(path)]
            sys.modules[name] = m
    out = {}
    for mod in modules:
        path = base / (mod.replace(".", "/") + ".py")
        name = f"{pkg}.{mod}"
        if not path.is_file():
            continue
        try:
            if name not in sys.modules:
                spec = importlib.util.spec_from_file_location(name, path)
                module = importlib.util.module_from_spec(spec)
                sys.modules[name] = module
                spec.loader.exec_module(module)
            out[mod] = sys.modules[name]
        except Exception:  # an optional peer module that cannot load in isolation is simply not compared
            sys.modules.pop(name, None)
    return out


REFS = {a: load(a, ("schemas", CONTRACT_MODULE.get(a, "tools.contracts"), "gateway")) for a in DEFAULTS}
AVAILABLE = [a for a, mods in REFS.items() if "schemas" in mods]


def defaults(cls) -> dict:
    out = {}
    for f in dataclasses.fields(cls):
        if f.default is not dataclasses.MISSING:
            out[f.name] = f.default
        elif f.default_factory is not dataclasses.MISSING and f.name != "today":
            out[f.name] = f.default_factory()
        else:
            out[f.name] = "<required>"
    return out


def request(agent: str = "quantum", **fields) -> dict:
    r = {"protocol_version": "1.0", "task_id": "contract-1", "agent_id": agent, "query": "Summarise the data", "objective": "Summarise the data", "allowed_tools": ["dataset_loader"]}
    return r | fields


MUTATIONS = [
    {}, {"deadline_seconds": 0.01}, {"max_output_tokens": 0}, {"max_model_calls": 100}, {"deadline_seconds": 3600}, {"query": ""}, {"context": []},
    {"objective": "a" * 8001}, {"task_id": "../x"}, {"unknown": 1}, {"deadline_seconds": False}, {"protocol_version": "9"}, {"max_model_calls": 101},
    {"allowed_tools": [""]}, {"max_output_tokens": 65537}, {"constraints": [1]}, {"task_id": "z" * 97}, {"query": "a" * 8000},
]
DATA = csv_bytes(classification_frame(60))


@unittest.skipUnless(AVAILABLE, "No specialist reference implementation found")
class ProtocolContractTests(unittest.TestCase):
    def each(self):
        for agent in AVAILABLE:
            with self.subTest(reference=agent):
                yield agent, REFS[agent]["schemas"]

    def test_references_found(self):
        print(f"\n  contract references loaded: {', '.join(AVAILABLE)}", file=sys.stderr)
        self.assertGreaterEqual(len(AVAILABLE), 1)

    def test_status_envelope_and_result_identical(self):
        for agent, ref in self.each():
            self.assertEqual([(s.name, s.value) for s in qs.Status], [(s.name, s.value) for s in ref.Status])
            self.assertEqual(defaults(qs.TaskRequest), defaults(ref.TaskRequest))
            mine, theirs = defaults(qs.AgentResult), defaults(ref.AgentResult)
            self.assertEqual((mine.pop("agent_id"), theirs.pop("agent_id")), ("quantum", agent))
            self.assertEqual(mine, theirs)
            self.assertEqual(list(qs.AgentResult("x").to_dict()), list(ref.AgentResult("x").to_dict()))

    def test_host_context_superset(self):
        atlas = set(defaults(REFS["atlas"]["schemas"].ExecutionContext)) if "atlas" in AVAILABLE else None
        mine = defaults(qs.ExecutionContext)
        for _agent, ref in self.each():
            for name, value in defaults(ref.ExecutionContext).items():
                if atlas is None or name in atlas:
                    self.assertEqual(mine[name], value, name)
        if atlas is not None:
            self.assertEqual(set(mine) - atlas, {"reasoning_model", "budget", "workspace", "spending_limit_usd", "pricing"})

    def test_request_validation_identical(self):
        def parsed(cls, raw):
            try:
                return ("accepted", dataclasses.asdict(cls.parse(raw)) | {"agent_id": "*"})
            except Exception as error:
                return ("rejected", getattr(error, "code", type(error).__name__), str(getattr(error, "status", "")))

        for agent, ref in self.each():
            for delta in MUTATIONS:
                self.assertEqual(parsed(qs.TaskRequest, request(**delta)), parsed(ref.TaskRequest, request(agent, **delta)), (agent, list(delta)))

    def test_peer_results_pass_quantum_protocol_rubric(self):
        from quantum.benchmarks.agents import protocol_valid

        for agent, ref in self.each():
            score, why = protocol_valid(ref.AgentResult("peer-1", status=ref.Status.COMPLETED).to_dict(), {}, {})
            self.assertEqual(score, 1.0, (agent, why))

    def test_foreign_request_and_host_roundtrip(self):
        for _agent, ref in self.each():
            foreign_req = ref.TaskRequest(**request(context={"dataset": "d.csv", "mode": "explore"}, allowed_tools=sorted(REGISTRY)))
            host = ref.ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=frozenset({"file_read"}), files={"d.csv": DATA})
            r = asyncio.run(execute_task(foreign_req, host, None))
            self.assertEqual(r.status, "completed", r.to_dict()["errors"])
            data = json.loads(json.dumps(r.to_dict(), allow_nan=False))
            self.assertEqual(ref.AgentResult(**data).to_dict(), data)
            self.assertIn(data["status"], {s.value for s in ref.Status})


@unittest.skipUnless("tools.contracts" in REFS.get("atlas", {}), "ATLAS contracts not found")
class BundleContractTests(unittest.TestCase):
    def test_bundle_schemas_identical(self):
        ac = REFS["atlas"]["tools.contracts"]
        for name in ("FINDING", "SOURCE", "CHECK", "CALC", "OUTPUT", "NUM", "CCY", "BASIS", "STR", "TEXT"):
            self.assertEqual(getattr(qc, name), getattr(ac, name), name)
        nc = REFS.get("nexus", {}).get("contracts")
        if nc is not None:
            self.assertEqual(qc.NEXT_STEP, nc.NEXT_STEP)

    def test_quantum_output_passes_atlas_and_titan_validation(self):
        from evaluations import fixtures

        from ..helpers import host as qhost
        from ..helpers import request as qrequest
        from ..helpers import run

        ac = REFS["atlas"]["tools.contracts"]
        tc = REFS.get("titan", {}).get("tools.contracts")
        ctxs = [{"dataset": "d.csv", "mode": "explore"}, {"dataset": "d.csv", "target": "y", "mode": "train", "candidates": ["logistic_regression"]},
                {"records": fixtures.specialist_records()}, fixtures.multi_agent()]
        for ctx in ctxs:
            r = run(qrequest("Analyse", ctx), qhost(files={"d.csv": DATA}))
            self.assertIn(r.status, {"completed", "partial"}, (ctx.get("mode"), r.errors))
            d = r.to_dict()
            ac.check_schema({k: d[k] for k in ("findings", "calculations", "sources", "verification", "risks", "limitations", "assumptions")}, ac.OUTPUT, output=True)
            for s in d["suggested_next_steps"]:
                if tc is not None:
                    tc.check_schema(s, tc.NEXT_STEP, output=True)
                if s["type"] == "delegation_suggestion":
                    self.assertEqual(set(s), {"type", "agent_id", "objective"})


@unittest.skipUnless("gateway" in REFS.get("atlas", {}), "ATLAS gateway not found")
class GatewayContractTests(unittest.TestCase):
    def test_gateway_dataclasses_identical(self):
        for agent in ("atlas", "titan", "nexus"):
            gw = REFS.get(agent, {}).get("gateway")
            if gw is None:
                continue
            with self.subTest(reference=agent):
                self.assertEqual(defaults(qgw.ModelRequest), defaults(gw.ModelRequest))
                self.assertEqual(defaults(qgw.ModelReply), defaults(gw.ModelReply))

    def test_atlas_gateway_objects_work_in_quantum(self):
        agw = REFS["atlas"]["gateway"]
        ash = REFS["atlas"]["schemas"]
        reply = json.dumps({"explanation": "A p-value measures how surprising the data are under the null hypothesis.", "note_ids": ["p-values"], "open_questions": []})
        host = ash.ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=frozenset({"model_use"}), retry_limit=1)
        req = request(query="What does a p-value mean?", objective="What does a p-value mean?", allowed_tools=sorted(REGISTRY), context={"mode": "research"})
        r = asyncio.run(execute_task(req, host, agw.MockGateway(agw.ModelReply(reply, 13, 8))))
        self.assertEqual((r.status, r.usage["model_calls"], r.usage["input_tokens"], r.usage["output_tokens"]), ("completed", 1, 13, 8))

        class JarvisAdapter:  # shaped like a JARVIS adapter written for ATLAS
            def __init__(self):
                self.calls = 0

            async def complete(self, request):
                self.calls += 1
                if self.calls == 1:
                    raise agw.RateLimited(0)
                return agw.ModelReply(reply, 20, 10)

        r = asyncio.run(execute_task(req, host, JarvisAdapter()))
        self.assertEqual((r.status, r.usage["model_calls"], r.usage["rate_limited"]), ("completed", 2, 1))


class ManifestContractTests(unittest.TestCase):
    def test_manifest_matches_peers_and_registry(self):
        mine = json.loads((ROOT / "agent.json").read_text(encoding="utf8"))
        self.assertEqual(mine, json.loads((ROOT / "quantum" / "agent.json").read_text(encoding="utf8")))
        self.assertEqual(sorted(mine["available_tools"]), sorted(REGISTRY))
        compared = 0
        for agent in AVAILABLE:
            peer = folder(agent).parent / "agent.json"
            if peer.is_file():
                with self.subTest(reference=agent):
                    self.assertEqual(list(mine), list(json.loads(peer.read_text(encoding="utf8"))))
                    compared += 1
        if not compared:
            self.skipTest("No peer manifest found")


if __name__ == "__main__":
    unittest.main()
