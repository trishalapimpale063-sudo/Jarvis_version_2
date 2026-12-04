import unittest

from titan.schemas import AgentResult
from titan.verification import figures, final_checks, vet_model_output


def payload(**kw):
    base = {"claims": [], "recommendations": [], "risks": [], "assumptions": [], "questions": [], "validation_experiments": [], "delegations": []}
    base.update(kw)
    return base


def claim(text, basis, ids=()):
    return {"text": text, "basis": basis, "source_ids": list(ids), "topic": "market"}


def joined(out):
    return "\n".join(f["text"] for f in out["findings"])


def failed(out):
    return [v["check"] for v in out["verification"] if v["status"] == "failed"]


class VerificationTests(unittest.TestCase):
    EVIDENCE = {"doc-1": "Example Office states: 38% of small businesses have no website."}

    def test_figure_extraction(self):
        self.assertEqual(figures("38% of 2,000 firms; INR 5 crore by 2027; 3 people"), {"38", "2000", "5"})
        self.assertEqual(figures("Interview 5 owners in 2026"), set())

    def test_supported_claim_kept_and_labelled_partial(self):
        out = vet_model_output(payload(claims=[claim("38% of small businesses have no website.", "verified_fact", ["doc-1"])]), self.EVIDENCE, "", [], None)
        self.assertIn("[Partially supported] 38% of small businesses", joined(out))
        self.assertEqual(failed(out), [])

    def test_invented_market_figures_removed(self):
        data = payload(
            claims=[
                claim("The Indian web design market is worth USD 4.2 billion.", "verified_fact"),
                claim("Clinics spend 25000 on websites each year.", "hypothesis"),
                claim("38% of small businesses and 70% of clinics lack sites.", "research_estimate", ["doc-1"]),
            ]
        )
        out = vet_model_output(data, self.EVIDENCE, "query without numbers", [], None)
        self.assertEqual(out["findings"], [])
        self.assertEqual(sorted(failed(out)), ["invented_figure", "invented_figure", "untraceable_figure"])
        self.assertIn("3 model statement(s) were removed", out["limitations"][0])

    def test_missing_and_bogus_sources(self):
        out = vet_model_output(payload(claims=[claim("Competition is intense.", "verified_fact", ["doc-999"])]), self.EVIDENCE, "", [], None)
        self.assertIn("[Unverified] Competition is intense.", joined(out))
        self.assertEqual(failed(out), ["missing_source", "missing_source"])

    def test_user_supplied_numbers_must_match_inputs(self):
        ok = vet_model_output(payload(claims=[claim("The budget is INR 50000.", "user_supplied", ["task-input"])]), {}, '{"budget": "50000"}', [], None)
        self.assertIn("[Assumption] The budget is INR 50000.", joined(ok))
        bad = vet_model_output(payload(claims=[claim("The budget is INR 90000.", "user_supplied", ["task-input"])]), {}, '{"budget": "50000"}', [], None)
        self.assertEqual(failed(bad), ["untraceable_figure"])

    def test_guarantees_deception_and_contradictions_removed(self):
        data = payload(
            claims=[claim("This business is guaranteed to succeed.", "hypothesis")],
            recommendations=[
                {"text": "Post fake reviews to build trust.", "rationale": "Social proof."},
                {"text": "Raise funding and hire a sales team now.", "rationale": "Move fast."},
                {"text": "Interview clinic owners before building.", "rationale": "Demand is untested."},
            ],
            assumptions=["Revenue grows 40% per month."],
            questions=["Which city first?"],
            validation_experiments=[{"hypothesis": "clinics will pay", "method": "preorder", "success_signal": "deposits"}],
            delegations=[{"agent_id": "atlas", "objective": "cash plan"}],
        )
        out = vet_model_output(data, {}, "", [], "unvalidated")
        self.assertEqual(sorted(failed(out)), ["contradictory_recommendation", "guarantee_language", "unsafe_recommendation"])
        self.assertIn("[Recommendation] Interview clinic owners", joined(out))
        self.assertIn("optimistic_growth", [v["check"] for v in out["verification"] if v["status"] == "qualified"])
        self.assertEqual([s["type"] for s in out["next_steps"]], ["clarification_question", "validation_experiment", "delegation_suggestion"])

    def test_final_checks(self):
        result = AgentResult("t")
        result.findings = [{"text": "[Contradicted] x", "source_ids": ["doc-1"]}, {"text": "[Assumption] Users said it is risk-free", "source_ids": ["task-input"]}]
        result.calculations = [
            {"name": "growth_rate", "value": "150", "unit": "%", "formula": "", "inputs": {}, "basis": "hypothetical", "source_ids": ["task-input"]},
            {"name": "low / revenue", "value": "10", "unit": "INR", "formula": "", "inputs": {}, "basis": "hypothetical", "source_ids": ["task-input"]},
            {"name": "conversion_rate", "value": "35", "unit": "%", "formula": "", "inputs": {}, "basis": "hypothetical", "source_ids": ["task-input"]},
        ]
        final_checks(result, "unvalidated")
        by = {v["check"]: v["status"] for v in result.verification}
        self.assertEqual(by["optimistic_growth"], "qualified")
        self.assertEqual(by["optimistic_conversion"], "qualified")
        self.assertEqual(by["unsupported_projection"], "qualified")
        self.assertEqual(by["guarantee_language"], "qualified")
        self.assertEqual(by["evidence_status"], "failed")


if __name__ == "__main__":
    unittest.main()
