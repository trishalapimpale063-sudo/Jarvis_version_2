"""Cross-agent contract tests against the ATLAS reference implementation (read-only import).

ATLAS is located via TITAN_ATLAS_PATH or a sibling ALTAS/ATLAS directory. Bytecode writing
is disabled before import so the ATLAS tree is not modified. Tests skip when ATLAS is absent.
"""

import asyncio
import dataclasses
import json
import os
import sys
import unittest
from decimal import Context, Decimal, localcontext
from pathlib import Path

from titan import execute_task
from titan import gateway as tgw
from titan import schemas as ts
from titan.tools import contracts as tc
from titan.tools.registry import REGISTRY

from .helpers import BRIEF, TODAY, request, tool

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = [os.environ.get("TITAN_ATLAS_PATH", ""), str(ROOT.parent / "ALTAS"), str(ROOT.parent / "ATLAS")]
ATLAS_DIR = next((p for p in CANDIDATES if p and (Path(p) / "atlas" / "schemas.py").is_file()), None)
if ATLAS_DIR:
    sys.dont_write_bytecode = True
    sys.path.insert(0, ATLAS_DIR)
    import atlas.gateway as agw
    import atlas.schemas as asch
    import atlas.tools.contracts as ac
    import atlas.tools.finance as afin

    sys.path.remove(ATLAS_DIR)


def defaults(cls):
    out = {}
    for f in dataclasses.fields(cls):
        if f.default is not dataclasses.MISSING:
            out[f.name] = f.default
        elif f.default_factory is not dataclasses.MISSING and f.name != "today":
            out[f.name] = f.default_factory()
        else:
            out[f.name] = "<required>"
    return out


@unittest.skipUnless(ATLAS_DIR, "ATLAS reference implementation not found")
class AtlasContractTests(unittest.TestCase):
    def test_status_and_envelopes_identical(self):
        self.assertEqual([(s.name, s.value) for s in ts.Status], [(s.name, s.value) for s in asch.Status])
        self.assertEqual(defaults(ts.TaskRequest), defaults(asch.TaskRequest))
        titan_result, atlas_result = defaults(ts.AgentResult), defaults(asch.AgentResult)
        self.assertEqual(titan_result.pop("agent_id"), "titan")
        self.assertEqual(atlas_result.pop("agent_id"), "atlas")
        self.assertEqual(titan_result, atlas_result)
        self.assertEqual(list(ts.AgentResult("x").to_dict()), list(asch.AgentResult("x").to_dict()))

    def test_host_context_is_superset(self):
        titan_ctx, atlas_ctx = defaults(ts.ExecutionContext), defaults(asch.ExecutionContext)
        for name, value in atlas_ctx.items():
            self.assertEqual(titan_ctx[name], value, name)
        self.assertEqual(set(titan_ctx) - set(atlas_ctx), {"research_lookup"})

    def test_bundle_schemas_identical(self):
        for name in ("FINDING", "SOURCE", "CHECK", "CALC", "OUTPUT", "NUM", "CCY", "BASIS", "STR", "TEXT"):
            self.assertEqual(getattr(tc, name), getattr(ac, name), name)

    def test_gateway_dataclasses_identical(self):
        for t, a in ((tgw.ModelRequest, agw.ModelRequest), (tgw.ModelReply, agw.ModelReply)):
            self.assertEqual(defaults(t), defaults(a))

    def test_titan_outputs_pass_atlas_validation_and_roundtrip(self):
        out = tool("business_idea_validator", {"brief": BRIEF})
        out.pop("next_steps")
        ac.check_schema(out, ac.OUTPUT, output=True)
        result = asyncio.run(execute_task(request("Evaluate my clinic website business idea", context={"brief": BRIEF}), ts.ExecutionContext(frozenset(REGISTRY), today=TODAY)))
        data = json.loads(json.dumps(result.to_dict()))
        self.assertEqual(asch.AgentResult(**data).to_dict(), data)
        self.assertIn(data["status"], {s.value for s in asch.Status})
        for step in data["suggested_next_steps"]:
            if step["type"] == "delegation_suggestion":
                self.assertEqual(set(step), {"type", "agent_id", "objective"})

    def test_atlas_built_host_objects_work_in_titan(self):
        payload = {"claims": [{"text": "Clinic owners named booking gaps.", "basis": "user_supplied", "source_ids": ["task-input"], "topic": "problem"}], "recommendations": [], "risks": [], "assumptions": [], "questions": [], "validation_experiments": [], "delegations": []}

        class JarvisAdapter:
            """Shaped like a JARVIS adapter written for ATLAS: returns ATLAS ModelReply objects."""

            def __init__(self):
                self.calls = 0

            async def complete(self, request):
                self.calls += 1
                if self.calls == 1:
                    raise agw.RateLimited(0)
                return agw.ModelReply(json.dumps(payload), 50, 20)

        host = asch.ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=frozenset({"model_use"}), today=TODAY, retry_limit=1)
        result = asyncio.run(execute_task(request("Evaluate my clinic website business idea", context={"brief": BRIEF, "use_model": True}), host, JarvisAdapter()))
        self.assertEqual(result.usage["model_calls"], 2)
        self.assertIn("[Assumption] Clinic owners named booking gaps.", "\n".join(f["text"] for f in result.findings))
        self.assertEqual(result.status, "completed")

    def test_shared_formulas_agree(self):
        with localcontext(Context(prec=60)):
            a = afin.break_even({"currency": "INR", "price": "100", "variable_cost": "37", "fixed_cost": "1000"})
            t = tool("business_calculator", {"operation": "break_even", "currency": "INR", "price": "100", "variable_cost": "37", "fixed_cost": "1000"})
            pick = lambda out, name: Decimal(next(c["value"] for c in out["calculations"] if c["name"] == name))  # noqa: E731
            self.assertEqual(pick(a, "break_even_units"), pick(t, "break_even_units"))
            self.assertEqual(pick(a, "contribution_per_unit"), pick(t, "contribution_per_unit"))
            a = afin.ratios({"operation": "gross_margin", "currency": "INR", "gross_profit": "130", "revenue": "390"})
            t = tool("business_calculator", {"operation": "gross_margin", "currency": "INR", "revenue": "390", "cogs": "260"})
            self.assertEqual(pick(a, "gross_margin").quantize(Decimal("1e-10")), pick(t, "gross_margin").quantize(Decimal("1e-10")))
            a = afin.financial({"operation": "growth_rate", "old": "300", "new": "355"})
            t = tool("business_calculator", {"operation": "growth_rate", "old": "300", "new": "355"})
            self.assertEqual(pick(a, "growth_rate").quantize(Decimal("1e-10")), pick(t, "growth_rate").quantize(Decimal("1e-10")))

    def test_manifest_keys_match(self):
        atlas_manifest = json.loads((Path(ATLAS_DIR) / "agent.json").read_text(encoding="utf8"))
        titan_manifest = json.loads((ROOT / "agent.json").read_text(encoding="utf8"))
        self.assertEqual(list(titan_manifest), list(atlas_manifest))


if __name__ == "__main__":
    unittest.main()
