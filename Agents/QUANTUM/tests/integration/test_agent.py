import asyncio
import json
import time
import unittest

from evaluations import fixtures
from quantum import execute_task
from quantum.gateway import MockGateway, ModelReply, RateLimited
from quantum.memory import ScopedMemory
from quantum.registry import REGISTRY
from quantum.schemas import ExecutionContext, ResourceBudget

from ..helpers import FAST, classification_frame, csv_bytes, example, host, request, run, tempdir, texts

DATA = {"d.csv": csv_bytes(classification_frame(300))}


class AgentTests(unittest.TestCase):
    def test_explore_minimal_workflow_no_training(self):
        r = run(request("Give me an overview of this data", {"dataset": "d.csv"}), host(files=DATA))
        self.assertEqual(r.status, "completed")
        self.assertNotIn("model_trainer", r.usage["tools"])
        self.assertIn("descriptive_statistics", r.usage["tools"])
        self.assertTrue(any(c["name"].startswith("visualization:") for c in r.calculations))

    def test_what_is_question_about_a_column_is_computed_not_explained(self):
        r = run(request("What is the sample standard deviation of x1?", {"dataset": "d.csv"}), host(files=DATA))
        self.assertIn("descriptive_statistics", r.usage["tools"])
        self.assertNotIn("method_reference", r.usage["tools"])
        r = run(request("What is the standard deviation?"), host())
        self.assertIn("method_reference", r.usage["tools"], "without data the same wording is a concept question")

    def test_summary_answers_the_question(self):
        sales = {"s.csv": example("sales_synthetic.csv"), "c.csv": example("confounded_synthetic.csv")}
        r = run(request("What is the average number of units and which region has the most orders?", {"dataset": "s.csv"}), host(files=sales))
        self.assertIn("'units': mean 20.205", r.summary)
        self.assertIn("'region': most frequent 'north'", r.summary)
        self.assertNotIn("Data quality: 0 issue", r.summary, "a clean audit is noise when quality was not asked about")
        r = run(request("Do higher ice cream sales cause more swimming incidents?", {"dataset": "c.csv"}), host(files=sales))
        self.assertTrue(r.summary.startswith("The question is causal, but these are observational data"))
        self.assertIn("'temperature_c'", r.summary)
        self.assertIn("may be a common cause of both, or a consequence", r.summary)
        r = run(request("Does a higher unit price cause more units sold?", {"dataset": "s.csv"}), host(files=sales))
        self.assertIn("no meaningful linear association", r.summary)
        self.assertNotIn("third variable", r.summary)

    def test_concept_question_summary_is_the_explanation(self):
        r = run(request("What does a p-value actually mean?"), host())
        self.assertTrue(r.summary.startswith("What a p-value does and does not mean: A p-value is the probability"))

    def test_blocked_result_states_its_error(self):
        ctx = ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=frozenset({"file_read"}), files=DATA, budget=FAST)
        r = run(request("Predict y", {"dataset": "d.csv", "target": "y", "mode": "train"}), ctx)
        self.assertEqual(r.status, "blocked")
        self.assertEqual(r.errors[0]["code"], "permission_denied", "a blocked result must say why in errors")

    def test_baseline_harness_spending_gate(self):
        from evaluations import llm_baseline
        from quantum.schemas import TaskError

        with self.assertRaises(TaskError) as cm:
            asyncio.run(llm_baseline.run(MockGateway(), ["m"], {}, 0.0))
        self.assertEqual(cm.exception.code, "pricing_unknown")
        with self.assertRaises(TaskError) as cm:
            asyncio.run(llm_baseline.run(MockGateway(), ["m"], {"m": {"input_per_mtok": 3, "output_per_mtok": 15}}, 0.0))
        self.assertEqual(cm.exception.code, "spending_limit")

    def test_average_question_does_not_train(self):
        r = run(request("What is the average x1 by group?", {"dataset": "d.csv", "group_by": "group"}), host(files=DATA))
        self.assertEqual(r.status, "completed")
        self.assertNotIn("model_trainer", r.usage["tools"])

    def test_train_target_resolved_from_query(self):
        r = run(request("Predict y from the other columns", {"dataset": "d.csv", "candidates": ["logistic_regression"]}), host(files=DATA))
        self.assertEqual(r.status, "completed", r.errors)
        self.assertIn("model_trainer", r.usage["tools"])

    def test_missing_target_asks(self):
        r = run(request("Train a model on this", {"dataset": "d.csv", "mode": "train"}), host(files=DATA))
        self.assertEqual(r.status, "needs_clarification")
        self.assertTrue(any(s["type"] == "clarification_question" for s in r.suggested_next_steps))

    def test_training_without_grant_blocked(self):
        ctx = ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=frozenset({"file_read"}), files=DATA, budget=FAST)
        r = run(request("Predict y", {"dataset": "d.csv", "target": "y", "mode": "train"}), ctx)
        self.assertEqual(r.status, "blocked")
        self.assertTrue(r.requires_confirmation)
        self.assertTrue(any(f["text"].startswith("[Data quality]") for f in r.findings), "the permitted steps still ran")

    def test_tool_must_be_granted_twice(self):
        req = request("Summarise", {"steps": [{"tool": "descriptive_statistics", "inputs": {"dataset": "main"}}]}, allowed_tools=["dataset_loader"])
        r = run(req, host(files=DATA))
        self.assertEqual(r.status, "blocked")
        self.assertEqual(r.errors[0]["code"], "tool_denied")

    def test_explicit_steps(self):
        steps = [{"tool": "dataset_loader", "inputs": {"dataset": "main", "file": "d.csv"}}, {"tool": "hypothesis_test", "inputs": {"operation": "compare_groups", "dataset": "main", "outcome": "x1", "group": "y"}}]
        r = run(request("Compare x1 by y", {"steps": steps}), host(files=DATA))
        self.assertEqual(r.status, "completed")
        self.assertEqual(r.usage["tools"], ["dataset_loader", "hypothesis_test"])

    def test_report_generation(self):
        r = run(request("Overview", {"dataset": "d.csv", "report": True}), host(files=DATA))
        md = next(c for c in r.calculations if c["name"] == "report_markdown")["inputs"]["markdown"]
        self.assertTrue(md.startswith("# QUANTUM analysis"))
        self.assertIn("## Findings", md)

    def test_model_outage_keeps_deterministic_results(self):
        class Down:
            async def complete(self, request):
                raise ConnectionError("provider down")

        r = run(request("Is x1 associated with x2?", {"dataset": "d.csv", "x": "x1", "y": "x2", "mode": "statistics"}), host(files=DATA), Down())
        self.assertEqual(r.status, "completed")
        self.assertEqual(r.usage["model_calls"], 0)
        r2 = run(request("Explain what a p-value means"), host(), Down())
        self.assertEqual(r2.status, "partial")
        self.assertTrue(any(f["text"].startswith("[Analysis] What a p-value") for f in r2.findings), "curated notes still returned")

    def test_research_mode_with_mock_and_grounding(self):
        reply = ModelReply(json.dumps({"explanation": "Use 0.05 as alpha; about 97% of studies misuse p-values.", "note_ids": ["p-values"], "open_questions": ["How common is p-hacking?"]}), 50, 20)
        r = run(request("Explain what a p-value means"), host(), MockGateway(reply))
        self.assertEqual(r.status, "completed")
        text = texts(r)
        self.assertIn("[Unverified] Model explanation", text)
        self.assertIn("Numbers not found in the reference notes", text)
        self.assertIn("97", text.split("Numbers not found")[1])
        self.assertEqual(r.usage["model_calls"], 1)

    def test_rate_limit_retry_and_budget(self):
        class Flaky:
            calls = 0

            async def complete(self, request):
                Flaky.calls += 1
                if Flaky.calls == 1:
                    raise RateLimited(0)
                return ModelReply(json.dumps({"explanation": "ok", "note_ids": [], "open_questions": []}), 5, 5)

        r = run(request("Explain cross-validation"), host(retry_limit=1), Flaky())
        self.assertEqual((r.usage["model_calls"], r.usage["rate_limited"]), (2, 1))
        r = run(request("Explain cross-validation", max_model_calls=0), host(), MockGateway())
        self.assertEqual(r.usage["model_calls"], 0)

    def test_cell_values_never_sent_to_model(self):
        gw = MockGateway()
        df = classification_frame(80)
        df["secret_note"] = "PATIENT-ID-778899"
        run(request("Predict something useful here", {"dataset": "d.csv", "mode": "train"}), host(files={"d.csv": csv_bytes(df)}), gw)
        sent = json.dumps([r.messages for r in gw.requests])
        self.assertTrue(gw.requests, "objective parsing should have consulted the model")
        self.assertNotIn("PATIENT-ID-778899", sent)
        self.assertIn("secret_note", sent)

    def test_memory_applied_only_when_approved(self):
        mem = ScopedMemory(tempdir() / "m.sqlite3", "proj")
        mem.put("prefs", "analytical_preference", {"seed": 7, "folds": 3}, "user preference", approved=True)
        req = request("Overview", {"dataset": "d.csv", "memory_ids": ["prefs"]})
        denied = run(req, host(files=DATA, memory=mem))
        self.assertEqual(denied.status, "blocked")
        ok = run(req, host(files=DATA, memory=mem, permissions=frozenset({"file_read", "memory_read"}), approved_memory_ids=frozenset({"prefs"})))
        self.assertEqual(ok.status, "completed")
        self.assertTrue(any(s["kind"] == "approved_memory" for s in ok.sources))

    def test_cancellation_and_deadline(self):
        async def cancelled():
            ev = asyncio.Event()
            ctx = host(files=DATA, cancel=ev, budget=ResourceBudget(max_train_seconds=60))
            task = asyncio.create_task(execute_task(request("Predict y", {"dataset": "d.csv", "target": "y", "mode": "train"}), ctx))
            await asyncio.sleep(1.5)
            ev.set()
            return await task

        t = time.monotonic()
        r = asyncio.run(cancelled())
        self.assertEqual(r.status, "cancelled")
        self.assertLess(time.monotonic() - t, 15)
        r = run(request("Predict y", {"dataset": "d.csv", "target": "y", "mode": "train"}, deadline_seconds=1), host(files=DATA, budget=ResourceBudget(max_train_seconds=60)))
        self.assertEqual((r.status, r.errors[-1]["code"]), ("cancelled", "deadline"))

    def test_invalid_request_and_out_of_scope(self):
        r = run({"protocol_version": "1.0", "task_id": "x", "agent_id": "atlas", "query": "q", "objective": "q"})
        self.assertEqual((r.status, r.errors[0]["code"]), ("failed", "invalid_request"))
        r = run(request("Book me a flight to Paris"))
        self.assertEqual(r.status, "needs_clarification")
        r = asyncio.run(execute_task(request("x"), {"allowed_tools": ["dataset_loader"]}))
        self.assertEqual((r.status, r.errors[0]["code"]), ("blocked", "host_context"))

    def test_consequential_domain_requires_oversight(self):
        r = run(request("Predict which loan applicants will default", {"dataset": "d.csv", "target": "y", "mode": "train", "candidates": ["logistic_regression"]}), host(files=DATA))
        self.assertTrue(any("qualified professional" in x for x in r.risks))

    def test_result_is_strict_json(self):
        r = run(request("Overview", {"dataset": "d.csv"}), host(files=DATA))
        json.dumps(r.to_dict(), allow_nan=False)


if __name__ == "__main__":
    unittest.main()
