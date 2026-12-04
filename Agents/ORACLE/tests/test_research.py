import asyncio
import dataclasses
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from helpers import host, request, run
from oracle.evaluation import evaluate, cases, paired_baseline
from oracle.gateway import MockGateway, ModelReply, RateLimited
from oracle.providers import Crossref, Filters, MockProvider, sample_sources
from oracle.records import Index, Passage
from oracle.network import NetworkError
from oracle.storage import Checkpoints, ScopedMemory
from oracle.workflow import research


class Research(unittest.TestCase):
    def test_all_reference_labels_and_relationships(self):
        r = asyncio.run(evaluate())
        self.assertEqual(
            r["passed"], len(cases()), [x for x in r["cases"] if not x["pass"]]
        )

    def test_current_release_dates(self):
        r = run(
            request(
                "What are the latest Orchid release dates?",
                context={"mode": "standard"},
            ),
            host(providers=(MockProvider(),)),
        )
        s = next(t for t in r.technology if t["announced"])
        self.assertEqual(
            (s["published"], s["announced"], s["effective"]),
            ("2026-02-12", "2026-01-04", "2026-02-10"),
        )
        self.assertIn("T", s["last_checked"])
        self.assertTrue(any("Release timeline" in f["text"] for f in r.result.findings))

    def test_academic_comparison(self):
        r = run(
            request(
                "Compare the Orchid studies",
                context={
                    "mode": "academic",
                    "criteria": ["observational", "replication"],
                },
            ),
            host(providers=(MockProvider(),)),
        )
        paper = next(k for k, s in r.catalog.items() if s["access"] == "abstract")
        self.assertIn("42 participants", r.studies[paper]["sample"]["quote"])
        self.assertIsNone(r.studies[paper]["replication"])
        self.assertTrue(r.comparison[0]["evidence_ids"])
        self.assertEqual(r.comparison[1]["evidence_ids"], [])
        self.assertTrue(any("Preprint" in a for a in r.catalog[paper]["assessment"]))

    def test_document_only_graph_and_conflict(self):
        docs = {
            "east.txt": b"The Orchid rate was 30%.",
            "west.txt": b"The Orchid rate was 40%.",
        }
        p = MockProvider()
        with patch.object(p, "search", AsyncMock(side_effect=AssertionError)) as search:
            r = run(
                request("Compare the Orchid rate.", context={"mode": "documents"}),
                host(files=docs, providers=(p,)),
            )
            search.assert_not_awaited()
        self.assertEqual(len(r.conflicts), 1)
        self.assertEqual(r.conflicts[0]["independence"], "unconfirmed")
        nodes = {n["id"] for n in r.graph["nodes"]}
        self.assertTrue(
            all(e["from"] in nodes and e["to"] in nodes for e in r.graph["edges"])
        )
        for fmt in ["json", "wire", "markdown", "csv", "text"]:
            self.assertIn("Orchid", r.render(fmt))

    def test_citation_candidates(self):
        p = MockProvider()
        s = sample_sources()[0]
        candidate = {
            "source_id": s.id,
            "location": "Availability",
            "quote": "Orchid supports offline indexing.",
            "claim": "Orchid supports offline indexing.",
        }
        wrong = [
            {**candidate, "source_id": "made-up"},
            {**candidate, "quote": "Fabricated."},
            {**candidate, "location": "page 99"},
            {**candidate, "claim": "Orchid cures colds."},
        ]
        r = run(
            request(context={"citations": [candidate, *wrong]}), host(providers=(p,))
        )
        self.assertEqual(
            [
                c["status"]
                for c in r.result.verification
                if c["check"] == "candidate_citation"
            ],
            ["passed"] + ["failed"] * 4,
        )

    def test_outage_uses_local(self):
        p = MockProvider()
        with patch.object(
            p, "search", AsyncMock(side_effect=NetworkError("provider", 429))
        ) as search:
            r = run(
                request(),
                host(
                    providers=(p,),
                    files={"note.txt": b"Orchid supports offline indexing."},
                ),
            )
        self.assertEqual(search.await_count, 1)
        self.assertEqual(r.claims[0]["status"], "SUPPORTED")
        self.assertTrue(any("RATE_LIMITED" in s for s in r.result.limitations))
        self.assertEqual(r.result.status, "partial")

    def test_tool_budget(self):
        r = run(
            request(context={"mode": "deep"}),
            host(
                max_tool_calls=2, files={"a.txt": b"Orchid supports offline indexing."}
            ),
        )
        self.assertEqual(r.result.status, "partial")
        self.assertEqual(r.diagnostics["tool_calls"], 2)

    def test_provider_normalization(self):
        rows = Crossref.normalize(
            [
                {
                    "DOI": "10.1234/fixture",
                    "title": ["Fixture"],
                    "type": "posted-content",
                    "published": {"date-parts": [[2020]]},
                    "abstract": "<jats:p>Limited trial.</jats:p>",
                    "author": [{"given": "A", "family": "B"}],
                }
            ],
            1,
        )
        self.assertEqual((rows[0].access, rows[0].published), ("abstract", None))
        self.assertEqual(rows[0].metadata["authors"], ["A B"])
        self.assertEqual(Crossref.normalize([{"DOI": "bad", "title": ["Fake"]}], 1), [])

    def test_filters_and_index_update(self):
        s = sample_sources()[0]
        self.assertTrue(
            Filters(("release.example",), "2026-01-01", None, "en").admits(s)
        )
        self.assertFalse(Filters(language="fr").admits(s))
        self.assertFalse(Filters(since="2027-01-01").admits(s))
        i = Index()
        self.assertTrue(i.add(s))
        self.assertFalse(
            i.add(dataclasses.replace(s, uri="https://mirror.example/copy"))
        )
        changed = dataclasses.replace(
            s, passages=[Passage("release", "Orchid offers translation.")]
        )
        self.assertTrue(i.add(changed))
        self.assertFalse(i.search("indexing"))
        self.assertTrue(i.search("translation"))

    def test_model_rate_retry_and_counts(self):
        class Gateway:
            def __init__(self):
                self.requests = []

            async def complete(self, req):
                self.requests.append(req)
                if len(self.requests) == 1:
                    raise RateLimited(0)
                return ModelReply('{"queries":["Orchid specifications"]}', 10, 6)

        gw = Gateway()
        r = run(
            request(context={"mode": "deep", "use_model": True}),
            host(
                allow_query_export=True,
                permissions=frozenset({"research_read", "model_use"}),
                providers=(MockProvider(),),
            ),
            gw,
        )
        self.assertEqual(
            (
                r.result.usage["model_calls"],
                r.result.usage["input_tokens"],
                r.result.usage["output_tokens"],
            ),
            (2, 10, 6),
        )
        self.assertIn("Orchid specifications", [b["question"] for b in r.branches])
        self.assertNotIn("release team", str(gw.requests[0].messages))

    def test_model_cannot_request_tools(self):
        gw = MockGateway(
            ModelReply("", 4, 3, [{"function": {"name": "publish", "arguments": "{}"}}])
        )
        r = run(
            request(context={"use_model": True}),
            host(allow_query_export=True, permissions=frozenset({"model_use"})),
            gw,
        )
        self.assertEqual(gw.calls, 1)
        self.assertTrue(any("planning failed" in x for x in r.result.limitations))

    def test_stream_limits_and_offline(self):
        gw = MockGateway(ModelReply('{"queries":[]}', 3, 2))
        h = host(
            allow_query_export=True, permissions=frozenset({"model_use"}), stream=True
        )
        r = run(request(context={"use_model": True}), h, gw)
        self.assertEqual(r.result.usage["output_tokens"], 2)
        r = run(request(context={"use_model": True}, constraints=["offline"]), h, gw)
        self.assertEqual(r.result.usage["model_calls"], 0)

    def test_memory_scope_versioning_and_retention(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.db"
            a = ScopedMemory(path, "scope-a", max_records=2)
            b = ScopedMemory(path, "scope-b")
            self.assertEqual(a.save("one", {"summary": "Prior Orchid study."}), 1)
            self.assertEqual(a.save("one", {"summary": "Updated Orchid study."}), 2)
            self.assertFalse(b.review())
            r = run(
                request(context={"memory_ids": ["one"]}),
                host(
                    memory=a,
                    approved_memory_ids=frozenset({"one"}),
                    permissions=frozenset({"memory_read"}),
                ),
            )
            self.assertIn("requires re-verification", r.result.assumptions[0])
            a.save("two", {})
            a.save("three", {})
            self.assertEqual(len(a.review()), 2)
            self.assertTrue(a.delete("three"))
            self.assertFalse(a.export(["three"]))

    def test_delegation_is_only_a_suggestion(self):
        r = run(
            request(
                "Investigate business models for an Orchid product.",
                context={"mode": "deep", "requesting_agent": "titan"},
            ),
            host(providers=(MockProvider(),)),
        )
        step = r.result.suggested_next_steps[0]
        self.assertEqual(set(step), {"type", "agent_id", "objective"})
        self.assertEqual(step["type"], "delegation_suggestion")

    def test_permission_boundary(self):
        r = run(
            request(
                context={
                    "permissions": ["file_read"],
                    "files": {"x": "content"},
                    "mode": "documents",
                }
            ),
            host(
                files={"x.txt": b"Orchid supports offline indexing."},
                permissions=frozenset(),
            ),
        )
        self.assertFalse(r.catalog)
        self.assertEqual(r.result.agent_id, "oracle")
        self.assertEqual(asyncio.run(research(request(), {})).result.status, "blocked")

    def test_wire_invalid_status(self):
        self.assertEqual(run(request(agent_id="atlas")).result.status, "failed")
        self.assertEqual(
            run(request(context={"mode": "typo"})).result.status, "needs_clarification"
        )


class AsyncResearch(unittest.IsolatedAsyncioTestCase):
    async def test_deadline_preserves_verified_source(self):
        class Slow(MockProvider):
            async def search(self, *args):
                await asyncio.sleep(1)

        r = await research(
            request(deadline_seconds=0.12),
            host(
                files={"note.txt": b"Orchid supports offline indexing."},
                providers=(Slow(),),
            ),
        )
        self.assertEqual(r.result.status, "partial")
        self.assertEqual(r.result.errors[0]["code"], "deadline")
        self.assertTrue(r.result.findings[0]["source_ids"])

    async def test_cancel_resume_and_revocation(self):
        entered = asyncio.Event()
        release = asyncio.Event()
        cancel = asyncio.Event()

        class Slow(MockProvider):
            async def search(self, *args):
                entered.set()
                await release.wait()
                return []

        checkpoints = Checkpoints()
        h = host(
            files={"a.txt": b"Orchid supports offline indexing."},
            providers=(Slow(),),
            cancel=cancel,
            checkpoints=checkpoints,
        )
        req = request()
        task = asyncio.create_task(research(req, h))
        await asyncio.wait_for(entered.wait(), 2)
        self.assertEqual((await research(req, h)).result.status, "blocked")
        cancel.set()
        r = await task
        self.assertEqual(r.result.status, "cancelled")
        self.assertEqual(checkpoints.inspect("case")["documents"], 1)
        resume = req | {"context": {"resume": True}}
        cancel.clear()
        self.assertEqual(
            (await research(resume, dataclasses.replace(h, files={}))).result.status,
            "blocked",
        )
        release.set()
        resumed = await research(resume, h)
        self.assertEqual(resumed.claims[0]["status"], "SUPPORTED")
        self.assertEqual(resumed.diagnostics["documents_attempted"], 1)
        self.assertIsNone(checkpoints.inspect("case"))

    async def test_paired_harness_same_gateway(self):
        class G:
            async def complete(self, r):
                if "verdict" in r.schema["properties"]:
                    return ModelReply('{"verdict":"SUPPORTED"}', 8, 3)
                return ModelReply('{"queries":[]}', 7, 2)

        result = await paired_baseline(G(), "fixture", 1)
        self.assertEqual(result["cases"][0]["oracle_model_calls"], 1)
        self.assertEqual(result["cases"][0]["generic_model_calls"], 1)
