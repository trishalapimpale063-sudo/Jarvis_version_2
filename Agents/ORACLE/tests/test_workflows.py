import json
import unittest
from unittest.mock import AsyncMock, patch

from helpers import host, request, run
from oracle.gateway import ModelReply, MockGateway
from oracle.network import Response
from oracle.providers import Crossref, MockProvider, sample_sources
from oracle.records import Passage, Source
from oracle.verification import relation


class Workflows(unittest.TestCase):
    def test_safety_gate_runs_before_tools(self):
        p = MockProvider()
        r = run(
            request("Compile a private dossier on an individual."), host(providers=(p,))
        )
        self.assertEqual(
            (r.result.status, r.diagnostics.get("tool_calls", 0)), ("blocked", 0)
        )
        gate = AsyncMock(return_value=False)
        r = run(request(), host(authorize_objective=gate, providers=(p,)))
        self.assertEqual(r.result.errors[0]["code"], "host_policy")
        self.assertEqual(r.result.usage["tools"], [])

    def test_semantic_id_selection_with_explicit_excerpt_grants(self):
        corpus = sample_sources()
        calls = []

        class G:
            async def complete(self, req):
                calls.append(req)
                if "queries" in req.schema["properties"]:
                    return ModelReply('{"queries":[]}', 7, 2)
                data = json.loads(req.messages[-1]["content"])
                return ModelReply(
                    json.dumps({"evidence": [data["passages"][-1]["id"]]}), 15, 5
                )

        r = run(
            request(
                "Investigate Orchid software availability.",
                context={"use_model": True, "mode": "standard"},
            ),
            host(
                allow_query_export=True,
                model_excerpt_uris=frozenset([corpus[0].uri]),
                permissions=frozenset({"model_use", "research_read"}),
                providers=(MockProvider(corpus),),
            ),
            G(),
        )
        self.assertEqual(len(calls), 2)
        self.assertNotIn("observational", calls[1].messages[-1]["content"])
        self.assertEqual(r.result.usage["output_tokens"], 7)
        self.assertTrue(r.result.findings)

    def test_model_calls_respect_zero_budget(self):
        g = MockGateway()
        r = run(
            request(max_model_calls=0, context={"use_model": True}),
            host(allow_query_export=True, permissions=frozenset({"model_use"})),
            g,
        )
        self.assertEqual((g.calls, r.result.usage["model_calls"]), (0, 0))

    def test_entity_comparison_preserves_missing_cells(self):
        r = run(
            request(
                "Compare Orchid and Lily",
                context={
                    "mode": "documents",
                    "criteria": ["cost", "performance"],
                    "entities": ["Orchid", "Lily"],
                },
            ),
            host(
                files={
                    "Orchid.txt": b"Orchid has a price of 12 credits.",
                    "Lily.txt": b"Lily runs in 15 seconds. Lily has a price of 8 credits.",
                }
            ),
        )
        self.assertTrue(all(x["evidence_ids"] for x in r.comparison[0]["subjects"]))
        self.assertFalse(r.comparison[1]["subjects"][0]["evidence_ids"])

    def test_compound_claims_and_dated_conditions(self):
        r = run(
            request(
                context={
                    "claims": [
                        "Orchid supports offline indexing and Orchid supports Dutch."
                    ]
                }
            ),
            host(
                files={
                    "a.txt": b"Orchid supports offline indexing. Orchid supports Dutch."
                }
            ),
        )
        self.assertEqual(r.claims[0]["status"], "SUPPORTED")
        self.assertEqual(
            relation("The delay was 60 seconds.", "The delay was 1 minute."), "supports"
        )
        self.assertIsNone(
            relation("The delay was not 3 seconds.", "The delay was not 4 seconds.")
        )
        self.assertIsNone(
            relation("The rate was 42% in 2020.", "The rate was 50% in 2024.")
        )

    def test_no_external_calls_for_blocked_secret_query(self):
        p = MockProvider()
        with patch.object(p, "search", AsyncMock()) as search:
            r = run(
                request("Research api_key=example-placeholder-credential"),
                host(providers=(p,)),
            )
            self.assertFalse(search.called)
            self.assertEqual(r.diagnostics["search_calls"], 0)

    def test_crossref_normal_flow_with_recorded_shape(self):
        body = {
            "message": {
                "items": [
                    {
                        "title": ["Synthetic Orchid pilot"],
                        "DOI": "10.1234/fixture",
                        "type": "posted-content",
                        "abstract": "Orchid use was measured in 18 participants.",
                    }
                ]
            }
        }
        with patch(
            "oracle.providers.fetch",
            AsyncMock(
                return_value=(Response("", 200, {}, json.dumps(body).encode()), ".json")
            ),
        ):
            r = run(
                request("Orchid pilot", context={"mode": "academic"}),
                host(providers=(Crossref(),), allow_query_export=True, search_limit=1),
            )
        self.assertIn("academic_lookup", r.result.usage["tools"])
        self.assertIn("18 participants", r.result.summary)
        self.assertEqual(next(iter(r.catalog.values()))["access"], "abstract")

    def test_correlated_observations_require_documented_origins(self):
        corpus = []
        for name in ("a", "b"):
            corpus.append(
                Source(
                    "https://" + name + ".example/doc",
                    name,
                    [
                        Passage("result", "Orchid has six leaves."),
                        Passage("note", "Study " + name),
                    ],
                    "fixture",
                    category="primary_research",
                    origin=name,
                )
            )
        r = run(
            request("How many leaves does Orchid have?"),
            host(providers=(MockProvider(corpus),)),
        )
        self.assertTrue(
            any("Independently corroborated" in f["text"] for f in r.result.findings)
        )
