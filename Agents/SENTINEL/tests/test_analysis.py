import dataclasses
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sentinel import execute_task
from sentinel.dependencies import OSVProvider
from sentinel.evaluation import evaluate, fixture, host, request
from sentinel.gateway import HttpTransport, OpenAICompatibleGateway
from sentinel.memory import MemoryScope, ScopedMemory
from sentinel.reporting import assessment
from sentinel.scope import Limits, digest

ROOT = Path(__file__).resolve().parents[1]


async def analyze(mode, data, **kwargs):
    return await execute_task(request(mode), host(mode, data, **kwargs))


class AnalysisTests(unittest.IsolatedAsyncioTestCase):
    async def test_labeled_evaluation(self):
        metrics = await evaluate()
        self.assertEqual(metrics["failed"], 0, [i for i in metrics["cases"] if not i["passed"]])
        self.assertEqual(metrics["detection"]["extra_or_unsupported_findings"], 0)
        self.assertGreater(metrics["detection"]["true_negative"], 5)
        self.assertEqual(
            metrics["detection"]["total_emitted_findings"], metrics["detection"]["evidence_linked"]
        )

    async def test_dependency_boundaries_and_conditional_versions(self):
        versions = {
            "==1.25.3": "NOT_APPLICABLE",
            "==1.25.4": "CONFIRMED_AFFECTED_VERSION",
            "==1.26.4": "CONFIRMED_AFFECTED_VERSION",
            "==1.26.5": "NOT_APPLICABLE",
            "==1.26.40": "NOT_APPLICABLE",
            ">=2.0,<3": "NOT_APPLICABLE",
            "<1.25.4": "NOT_APPLICABLE",
            "<=1.25.4": "POTENTIALLY_AFFECTED",
            ">=1.26": "POTENTIALLY_AFFECTED",
            "==1.26.4; python_version < '3.8'": "POTENTIALLY_AFFECTED",
            "==1.26.5rc1": "POTENTIALLY_AFFECTED",
        }
        for spec, status in versions.items():
            with self.subTest(spec=spec):
                result = await analyze("dependencies", {"requirements.txt": ("urllib3" + spec).encode()})
                row = assessment(result)["inventory"][0]
                self.assertEqual(row["advisory_status"], status)
                self.assertEqual(row["advisories"][0]["fixed"], "1.26.5")

    async def test_supported_manifest_types(self):
        sources = {
            "pyproject.toml": b'[project]\ndependencies=["sample>=2"]',
            "uv.lock": b'[[package]]\nname="sample"\nversion="2.4.1"',
            "poetry.lock": b'[[package]]\nname="sample"\nversion="2.4.1"',
            "Pipfile.lock": b'{"default":{"sample":{"version":"==2.4.1"}}}',
            "METADATA": b"Name: sample\nVersion: 2.4.1\n",
            "package.json": b'{"dependencies":{"sample":"^2.4.1"}}',
            "package-lock.json": b'{"packages":{"":{"dependencies":{"sample":"2.4.1"}},"node_modules/sample":{"version":"2.4.1"},"node_modules/sample/node_modules/lib":{"version":"1.0"}}}',
            "yarn.lock": b'"sample@^2.4.0":\n  version "2.4.1"\n',
            "pnpm-lock.yaml": b"packages:\n  sample@2.4.1:\n    resolution: {}\n",
            "build.gradle.kts": b'implementation("org.example:sample:2.4.1")',
        }
        result = await analyze("dependencies", sources)
        rows = assessment(result)["inventory"]
        self.assertEqual(len(rows), 11)
        self.assertIn("transitive", {r["relationship"] for r in rows})
        self.assertEqual({r["ecosystem"] for r in rows}, {"PyPI", "npm", "Maven"})
        self.assertEqual(result.findings, [])

    async def test_provider_coordinates_cache_ranges_and_pagination(self):
        class HTTP:
            calls = 0

            async def request(self, method, path, body):
                self.calls += 1
                self.body = body
                return {
                    "next_page_token": "opaque",
                    "vulns": [
                        {
                            "id": "PYSEC-2021-108",
                            "affected": [
                                {
                                    "package": {"ecosystem": "PyPI", "name": "urllib3"},
                                    "ranges": [
                                        {
                                            "type": "ECOSYSTEM",
                                            "events": [{"introduced": "1.25.4"}, {"fixed": "1.26.5"}],
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                }

        p = OSVProvider([("PyPI", "urllib3", "1.26.4")])
        p.http = HTTP()
        pkg = {"package": "urllib3", "version": "1.26.4", "ecosystem": "PyPI"}
        self.assertEqual((await p.query(pkg | {"package": "private"}))["status"], "NOT_AUTHORIZED")
        self.assertEqual(p.http.calls, 0)
        data = await p.query(pkg)
        self.assertEqual(await p.query(pkg), data)
        self.assertEqual(p.http.calls, 1)
        self.assertEqual(data["status"], "PARTIAL")
        self.assertEqual(data["records"][0]["ranges"][0][1], {"fixed": "1.26.5"})

    async def test_static_rules_and_positive_controls(self):
        data = b"""import hashlib, logging, os, pickle
password = os.getenv("PASSWORD", "test-fixture")
hashlib.sha1(password.encode())
logging.info(password)
pickle.loads(payload)
"""
        result = await analyze("audit", {"app.py": data})
        rules = {x["rule"] for x in assessment(result)["issues"]}
        self.assertEqual(rules, {"SEC-LITERAL", "AUTH-HASH", "SRC-DESERIALIZE", "PRIV-LOG"})
        active = await analyze(
            "authentication", {"auth.py": b'token.decode(value, options={"verify_signature":False})'}
        )
        self.assertEqual(assessment(active)["issues"][0]["rule"], "AUTH-SIGNATURE")
        harmless = await analyze("audit", {"app.py": b'import tarfile\narchive.extractall(filter="data")'})
        self.assertFalse(harmless.findings)

    async def test_verification_requires_positive_and_negative_controls(self):
        a = await analyze("verify", {"policy.json": fixture("verification/before.json")})
        b = await analyze("verify", {"policy.json": fixture("verification/after.json")})
        self.assertEqual(
            [c["check"] for c in a.verification if c["status"] == "failed"], ["cross-account read denied"]
        )
        self.assertEqual([c["status"] for c in b.verification], ["passed"] * 6)
        deny_all = await analyze(
            "verify", {"policy.json": b'{"kind":"policy","default":"deny","rules":[]}'}
        )
        self.assertEqual(sum(c["status"] == "failed" for c in deny_all.verification), 2)
        malformed = await analyze("verify", {"policy.json": b'{"kind":"policy","rules":null}'})
        self.assertEqual(malformed.status, "partial")
        self.assertEqual(malformed.verification, [])

    async def test_compare_policy_revisions(self):
        comparison = json.loads(fixture("verification/comparison.json"))
        verified = await analyze("verify", {"verify.json": json.dumps(comparison).encode()})
        diff = assessment(verified)["observations"][0]
        self.assertEqual(diff["corrected_checks"], ["cross-account read denied"])
        self.assertEqual(diff["new_failures"], [])
        self.assertNotEqual(*diff["policy_digests"].values())
        comparison["after"]["rules"] = []
        denied = await analyze("verify", {"verify.json": json.dumps(comparison).encode()})
        self.assertEqual(len(assessment(denied)["observations"][0]["new_failures"]), 2)

    async def test_integrity_baselines(self):
        baseline = {"app.py": digest(b"old"), "missing.py": digest(b"old"), "settings.py": digest(b"same")}
        data = {"app.py": b"new", "settings.py": b"same", "added.py": b"new"}
        result = await analyze("integrity", data, baseline=baseline)
        statuses = {o["state"] for o in assessment(result)["observations"]}
        self.assertEqual(statuses, {"new", "changed", "unchanged", "not_observed"})
        self.assertEqual(len(result.findings), 1)
        planned = await analyze("integrity", data, baseline=baseline, expected_changes={"app.py"})
        self.assertEqual(planned.findings, [])
        partial = await analyze("integrity", data, baseline=baseline, limits=Limits(files=1))
        self.assertNotIn("not_observed", {o["state"] for o in assessment(partial)["observations"]})

    async def test_event_raw_content_never_appears(self):
        event = {
            "timestamp": "2026-01-01T00:00:00Z",
            "category": "permission_denied",
            "component": "private-user-42",
            "message": "private-password",
        }
        result = await analyze("incident", {"events.jsonl": json.dumps(event).encode()})
        output = json.dumps(result.to_dict())
        self.assertNotIn("private-user-42", output)
        self.assertNotIn("private-password", output)
        self.assertEqual(result.findings, [])
        self.assertEqual(len(assessment(result)["incident_response_plan"]), 7)

    async def test_reject_duplicate_json_keys(self):
        r = await analyze(
            "authorization",
            {"control.json": b'{"kind":"authorization","default_allow":true,"default_allow":false}'},
        )
        self.assertEqual(r.status, "partial")
        self.assertEqual(r.findings, [])

    def test_scoped_memory_correction_revocation_deletion_and_retention(self):
        from unittest.mock import patch

        (ROOT / ".work").mkdir(exist_ok=True)
        with TemporaryDirectory(dir=ROOT / ".work") as td:
            scope = MemoryScope(
                "demo", "sentinel", "task", {"memory_write", "memory_read", "memory_delete"}
            )
            path = Path(td) / "db.sqlite"
            mem = ScopedMemory(path, scope)
            key, sha = "a" * 20, "b" * 64
            self.assertEqual(mem.save(key, "OPEN", sha, sha, 1), 1)
            other = ScopedMemory(path, dataclasses.replace(scope, task="other"))
            self.assertEqual(other.export(), [])
            self.assertFalse(other.delete(key))
            with self.assertRaises(ValueError):
                mem.save(key, "REMEDIATED", sha, sha, 1)
            self.assertEqual(mem.save(key, "VERIFICATION_PENDING", sha, sha, 1, expected_revision=1), 2)
            self.assertEqual(mem.export()[0]["revision"], 2)
            with self.assertRaises(PermissionError):
                ScopedMemory(path, dataclasses.replace(scope, permissions=set())).export()
            self.assertTrue(mem.delete(key))
            self.assertEqual(mem.export(), [])
            mem.save(key, "OPEN", sha, sha, 1)
            with patch("sentinel.memory.time.time", return_value=9_000_000_000):
                self.assertEqual(mem.export(), [])

    def test_provider_configuration_boundaries(self):
        for url in ("file:///x", "http://example.org", "https://user:pass@example.org"):
            with self.assertRaises(ValueError):
                HttpTransport(url, 1)
        with self.assertRaises(ValueError):
            OpenAICompatibleGateway("https://example.org/v1", allow_remote=False)
