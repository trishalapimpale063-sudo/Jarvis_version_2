import unittest
from fractions import Fraction

from nexus.numeric import Expression, fmt, num
from nexus.schemas import TaskError

from ..helpers import calc_value, example, texts, tool

MATRIX = example("decision_matrix.json")["decision"]


class NumericTests(unittest.TestCase):
    def test_exact_conversion_and_format(self):
        self.assertEqual(num("0.1") + num("0.2"), Fraction(3, 10))
        self.assertEqual(fmt(Fraction(23, 60)), "0.383333")
        self.assertEqual(fmt(Fraction(-1, 10**9)), "0")
        for bad in (True, "abc", float("nan"), None):
            with self.assertRaises(TaskError):
                num(bad)

    def test_expression_is_restricted(self):
        e = Expression("users * price * 12 - max(cost, 10)", {"users", "price", "cost"})
        self.assertEqual(e({"users": Fraction(2), "price": Fraction(3), "cost": Fraction(5)}), Fraction(62))
        for bad in ("__import__('os')", "users.__class__", "open('x')", "[1 for x in y]", "lambda: 1", "users ** users", "unknown + 1", "abs(1, 2)"):
            with self.assertRaises(TaskError, msg=bad):
                Expression(bad, {"users"})
        with self.assertRaises(TaskError) as cm:
            Expression("1 / users", {"users"})({"users": Fraction(0)})
        self.assertEqual(cm.exception.code, "invalid_denominator")


class MatrixTests(unittest.TestCase):
    def test_exact_scores_and_hard_constraint_override(self):
        out = tool("weighted_decision_matrix", MATRIX)
        self.assertEqual(calc_value(out, "weighted_score:cloud"), "0.6")
        self.assertEqual(calc_value(out, "weighted_score:local"), "0.4")
        self.assertEqual(calc_value(out, "weighted_score:hybrid"), "0.383333")
        self.assertEqual(calc_value(out, "leader_margin"), "0.016667")
        meta = out["meta"]
        self.assertEqual(meta["overall"][0], "cloud")
        self.assertEqual(meta["leader"], "local")
        self.assertEqual(meta["top_infeasible"], "cloud")
        self.assertIn("highest weighted score (Cloud API, 0.6) violates a hard constraint", texts(out))

    def test_missing_scores_are_not_invented(self):
        bad = {**MATRIX, "scores": {**MATRIX["scores"], "hybrid": {"cost": 60, "quality": 7}}}
        with self.assertRaises(TaskError) as cm:
            tool("weighted_decision_matrix", bad)
        self.assertEqual(cm.exception.code, "missing_inputs")
        self.assertIn("hybrid.privacy", str(cm.exception))

    def test_weight_normalisation_and_illustrative_basis(self):
        crit = [{**c, "weight": c["weight"] * 10} for c in MATRIX["criteria"]]
        out = tool("weighted_decision_matrix", {**MATRIX, "criteria": crit, "weights_basis": "illustrative"})
        self.assertEqual(calc_value(out, "weighted_score:local"), "0.4")
        self.assertEqual(calc_value(out, "weight_normalisation"), "10")
        self.assertTrue(any("illustrative" in x for x in out["limitations"]))
        self.assertEqual(next(c for c in out["calculations"] if c["name"] == "weighted_score:local")["basis"], "hypothetical")

    def test_invalid_weights(self):
        zero = [{**c, "weight": 0} for c in MATRIX["criteria"]]
        with self.assertRaises(TaskError) as cm:
            tool("weighted_decision_matrix", {**MATRIX, "criteria": zero})
        self.assertEqual(cm.exception.code, "invalid_denominator")
        neg = [{**MATRIX["criteria"][0], "weight": -1}, *MATRIX["criteria"][1:]]
        with self.assertRaises(TaskError):
            tool("weighted_decision_matrix", {**MATRIX, "criteria": neg})

    def test_declared_scale_and_out_of_scale(self):
        crit = [dict(c) for c in MATRIX["criteria"]]
        crit[1]["scale"] = {"min": 0, "max": 10}
        out = tool("weighted_decision_matrix", {**MATRIX, "criteria": crit})
        # cloud quality 10 -> 1.0, local 6 -> 0.6, hybrid 7 -> 0.7 on the declared 0-10 scale.
        self.assertEqual(calc_value(out, "weighted_score:local"), "0.76")  # 0.2*1 + 0.6*0.6 + 0.2*1
        crit[1]["scale"] = {"min": 0, "max": 5}
        with self.assertRaises(TaskError):
            tool("weighted_decision_matrix", {**MATRIX, "criteria": crit})

    def test_weight_scenarios_show_priority_changes(self):
        out = tool("weighted_decision_matrix", {**MATRIX, "weight_scenarios": [{"name": "privacy first", "weights": {"privacy": 0.7, "quality": 0.1, "cost": 0.2}}]})
        self.assertIn("Priority set 'privacy first': best feasible option is Local model", texts(out))

    def test_conflicting_constraints(self):
        cons = [{"target": "cost", "op": ">=", "value": 90}, {"target": "cost", "op": "<=", "value": 50}]
        out = tool("weighted_decision_matrix", {**MATRIX, "constraints": cons})
        self.assertEqual(next(v for v in out["verification"] if v["check"] == "constraint_consistency")["status"], "failed")
        self.assertIsNone(out["meta"]["leader"])

    def test_pareto(self):
        alts = [*MATRIX["alternatives"], {"id": "worse", "name": "Worse local"}]
        scores = {**MATRIX["scores"], "worse": {"cost": 30, "quality": 5, "privacy": 8}}
        out = tool("pareto_analysis", {**MATRIX, "alternatives": alts, "scores": scores})
        self.assertEqual(out["meta"]["dominated"], {"worse": "local"})
        self.assertEqual(sorted(out["meta"]["front"]), ["cloud", "hybrid", "local"])


class ConstraintTests(unittest.TestCase):
    def test_feasible_eliminated_unknown_and_units(self):
        alts = [
            {"id": "a", "name": "A", "attributes": {"ram": {"value": 16, "unit": "GB"}, "licence": "MIT"}},
            {"id": "b", "name": "B", "attributes": {"ram": {"value": 8, "unit": "GB"}, "licence": "GPL"}},
            {"id": "c", "name": "C", "attributes": {"licence": "MIT"}},
        ]
        cons = [{"target": "ram", "op": ">=", "value": 12, "unit": "GB"}, {"target": "licence", "op": "in", "value": ["MIT", "Apache-2.0"]}]
        out = tool("constraint_filter", {"alternatives": alts, "constraints": cons})
        st = out["meta"]["status"]
        self.assertEqual((st["a"]["state"], st["b"]["state"], st["c"]["state"]), ("feasible", "eliminated", "unverified"))
        with self.assertRaises(TaskError) as cm:
            tool("constraint_filter", {"alternatives": alts, "constraints": [{"target": "ram", "op": ">=", "value": 12000, "unit": "MB"}]})
        self.assertEqual(cm.exception.code, "unit_mismatch")


class PairwiseTests(unittest.TestCase):
    def test_consistent_and_inconsistent(self):
        ok = tool("pairwise_comparison", {"items": ["q", "c", "p"], "comparisons": [{"a": "q", "b": "c", "value": 3}, {"a": "q", "b": "p", "value": 9}, {"a": "c", "b": "p", "value": 3}]})
        self.assertEqual(ok["verification"][0]["status"], "passed")
        self.assertAlmostEqual(ok["meta"]["weights"]["q"], 0.6923, places=3)
        bad = tool("pairwise_comparison", {"items": ["q", "c", "p"], "comparisons": [{"a": "q", "b": "c", "value": 9}, {"a": "c", "b": "p", "value": 9}, {"a": "p", "b": "q", "value": 9}]})
        self.assertEqual(bad["verification"][0]["status"], "failed")
        with self.assertRaises(TaskError):
            tool("pairwise_comparison", {"items": ["q", "c", "p"], "comparisons": [{"a": "q", "b": "c", "value": 3}]})


class UncertaintyTests(unittest.TestCase):
    def test_scenarios(self):
        out = tool("scenario_comparator", example("decision_scenarios.json")["scenarios"])
        picks = out["meta"]["picks"]
        self.assertEqual(picks["maximin"], "wait")
        self.assertEqual(picks["minimax_regret"], "buy")
        self.assertFalse(out["meta"]["robust"])
        self.assertNotIn("expected_value", picks)
        self.assertTrue(any("did not invent probabilities" in x for x in out["limitations"]))

    def test_scenario_probabilities_validated(self):
        data = example("decision_scenarios.json")["scenarios"]
        data["probability_basis"] = "estimated"
        for s, p in zip(data["scenarios"], ("0.5", "0.3", "0.3"), strict=True):
            s["probability"] = p
        with self.assertRaises(TaskError) as cm:
            tool("scenario_comparator", data)
        self.assertEqual(cm.exception.code, "invalid_probability")
        data["scenarios"][2]["probability"] = "0.2"
        out = tool("scenario_comparator", data)
        self.assertEqual(calc_value(out, "expected_value:build"), "44")  # 0.5*40 + 0.3*120 + 0.2*-60

    def test_scenario_model_expressions(self):
        data = {
            "alternatives": [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}],
            "scenarios": [{"id": "s1", "name": "S1"}, {"id": "s2", "name": "S2"}],
            "model": {"expressions": {"a": "users * 2", "b": "users + 50"}, "scenario_values": {"s1": {"users": 10}, "s2": {"users": 100}}},
        }
        out = tool("scenario_comparator", data)
        self.assertEqual(out["meta"]["table"]["a"]["s2"], 200)

    def test_regret(self):
        d = example("decision_scenarios.json")["scenarios"]
        out = tool("regret_matrix", {k: d[k] for k in ("alternatives", "outcomes", "objective", "unit")} | {"scenarios": [{"id": s["id"], "name": s["name"]} for s in d["scenarios"]]})
        self.assertEqual(out["meta"]["pick"], "buy")
        self.assertEqual(calc_value(out, "max_regret:build"), "60")

    def test_expected_value(self):
        out = tool("expected_value_calculator", {"probability_basis": "user_supplied", "alternatives": [{"id": "x", "name": "X", "outcomes": [{"label": "win", "probability": 0.25, "value": 100}, {"label": "lose", "probability": 0.75, "value": -20}]}]})
        self.assertEqual(calc_value(out, "expected_value:x"), "10")
        with self.assertRaises(TaskError) as cm:
            tool("expected_value_calculator", {"probability_basis": "user_supplied", "alternatives": [{"id": "x", "name": "X", "outcomes": [{"label": "a", "probability": 1.2, "value": 1}]}]})
        self.assertEqual(cm.exception.code, "invalid_probability")

    def test_decision_tree(self):
        tree = {
            "root": "d", "probability_basis": "estimated", "unit": "kINR",
            "nodes": [
                {"id": "d", "type": "decision", "name": "Pilot?", "branches": [{"label": "pilot", "to": "c", "cost": 10}, {"label": "skip", "to": "t0"}]},
                {"id": "c", "type": "chance", "branches": [{"label": "works", "to": "t1", "probability": 0.6}, {"label": "fails", "to": "t2", "probability": 0.4}]},
                {"id": "t0", "type": "terminal", "value": 20},
                {"id": "t1", "type": "terminal", "value": 80},
                {"id": "t2", "type": "terminal", "value": -20},
            ],
        }
        out = tool("decision_tree_builder", tree)
        self.assertEqual(out["meta"]["policy"], {"d": "pilot"})  # 0.6*80 + 0.4*-20 - 10 = 30 > 20
        self.assertEqual(calc_value(out, "decision_tree_root_value"), "30")
        tree["nodes"][2] = {"id": "t0", "type": "decision", "branches": [{"label": "loop", "to": "d"}]}
        with self.assertRaises(TaskError) as cm:
            tool("decision_tree_builder", tree)
        self.assertEqual(cm.exception.code, "cycle")

    def test_cost_benefit(self):
        data = {
            "currency": "INR", "horizon_months": 12, "discount_rate_annual": "0.12",
            "options": [{"id": "gpu", "name": "Buy GPU", "costs": [{"name": "GPU", "amount": 120000, "frequency": "one_time"}], "benefits": [{"name": "API savings", "amount": 8000, "frequency": "monthly", "basis": "estimated"}]}],
        }
        out = tool("cost_benefit_calculator", data)
        self.assertEqual(calc_value(out, "net_benefit:gpu"), "-24000")
        self.assertEqual(calc_value(out, "benefit_cost_ratio:gpu"), "0.8")
        self.assertIn("no payback within the horizon", texts(out))
        data["options"][0]["costs"][0]["currency"] = "USD"
        with self.assertRaises(TaskError) as cm:
            tool("cost_benefit_calculator", data)
        self.assertEqual(cm.exception.code, "unit_mismatch")


class SensitivityTests(unittest.TestCase):
    MODEL = {
        "variables": {"users": {"base": 500, "low": 100, "high": 2000, "basis": "estimated"}, "price": {"base": 10, "low": 8, "high": 12}},
        "alternatives": {"build": "users * price * 12 - 40000", "buy": "users * price * 12 * 0.8 - 10000"},
        "objective": "maximize",
        "unit": "INR",
    }

    def test_one_variable_exact_breakpoint(self):
        out = tool("sensitivity_analyzer", {"operation": "one_variable", "variable": "users", **self.MODEL})
        (root, before, after, exact), = out["meta"]["breakpoints"]
        self.assertEqual((root, before, after, exact), (Fraction(1250), "buy", "build", True))
        self.assertIn("At users = 1250", texts(out))

    def test_tornado_and_corners(self):
        out = tool("sensitivity_analyzer", {"operation": "tornado", **self.MODEL})
        self.assertEqual(out["meta"]["leader"], "buy")
        self.assertEqual(out["meta"]["ranking"][0], "users")
        self.assertIn("users", out["meta"]["flipping"])
        self.assertFalse(out["meta"]["robust"])

    def test_weight_breakpoints_are_exact(self):
        out = tool("sensitivity_analyzer", {"operation": "weights", **MATRIX})
        iv = out["meta"]["intervals"]
        self.assertEqual(iv["cost"]["low"], Fraction(5, 29))
        self.assertEqual(iv["cost"]["below"], "hybrid")
        self.assertEqual(iv["quality"]["high"], Fraction(5, 8))
        self.assertEqual(iv["privacy"]["low"], Fraction(3, 19))
        self.assertEqual(out["meta"]["nearest"], (Fraction(1, 40), "quality"))
        self.assertFalse(out["meta"]["robust"])


if __name__ == "__main__":
    unittest.main()
