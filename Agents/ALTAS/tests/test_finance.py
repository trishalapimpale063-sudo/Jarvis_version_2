import unittest

from atlas.schemas import TaskError
from atlas.tools.contracts import OUTPUT, check_schema
from atlas.tools.finance import TOOLS


def calc(tool, **args):
    spec = next(t for t in TOOLS if t.name == tool)
    check_schema(args, spec.inputs)
    result = spec.run(args, None, None)
    check_schema(result, OUTPUT, True)
    return result


class FinanceTests(unittest.TestCase):
    def test_ratio_variants(self):
        for operation, inputs, expected in [
            ("gross_margin", {"gross_profit": 17, "revenue": 40}, "42.5"),
            ("current_ratio", {"current_assets": 45, "current_liabilities": 20}, "2.25"),
            ("liabilities_to_equity", {"liabilities": 125, "equity": 100}, "1.25"),
        ]:
            with self.subTest(operation=operation):
                out = calc("ratio_calculator", currency="INR", operation=operation, **inputs)
                self.assertEqual(out["calculations"][0]["value"], expected)

    def test_income_and_cash(self):
        out = calc(
            "statement_analyzer",
            currency="INR",
            operation="income_statement",
            revenue=200,
            total_expenses=150,
            reported_net_income=40,
        )
        self.assertEqual([row["value"] for row in out["calculations"]], ["50", "25"])
        self.assertEqual(out["verification"][0]["status"], "failed")
        out = calc(
            "financial_calculator",
            currency="EUR",
            operation="cash_flow",
            opening_cash=75,
            inflows=30,
            outflows=44,
        )
        self.assertEqual([row["value"] for row in out["calculations"]], ["-14", "61"])

    def test_interest_and_ratios(self):
        for op, expected, extra in [
            ("simple_interest", "110", {}),
            ("compound_interest", "110.25", {"periods_per_year": 1}),
        ]:
            out = calc(
                "financial_calculator",
                operation=op,
                currency="INR",
                years=2,
                principal=100,
                rate_pct=5,
                **extra,
            )
            self.assertEqual(out["calculations"][0]["value"], expected)
        self.assertEqual(
            calc("ratio_calculator", currency="USD", operation="net_margin", revenue=80, net_income=-10)[
                "calculations"
            ][0]["value"],
            "-12.5",
        )

    def test_threshold_and_invalid_units(self):
        self.assertEqual(
            calc("break_even", currency="INR", price=10, fixed_cost=20, variable_cost=3)["calculations"][
                -1
            ]["value"],
            "3",
        )
        self.assertTrue(
            calc("break_even", currency="USD", price=1, fixed_cost=10, variable_cost=2)["risks"]
        )
        with self.assertRaises(TaskError):
            calc("break_even", currency="USD/INR", price=1, fixed_cost=10, variable_cost=0)
        with self.assertRaises(TaskError):
            calc("financial_calculator", operation="growth_rate", old=0, new=20)

    def test_statements_budget_and_scenarios(self):
        self.assertEqual(
            calc(
                "statement_analyzer",
                operation="balance_sheet",
                currency="EUR",
                assets=6,
                liabilities=3,
                equity=1,
            )["verification"][0]["status"],
            "failed",
        )
        self.assertEqual(
            calc(
                "budget_analyzer",
                currency="GBP",
                period="month",
                basis="actual",
                income=[{"name": "Sales", "amount": 30}],
                expenses=[],
            )["calculations"][-1]["value"],
            "30",
        )
        s = dict(
            name="Base",
            units=10,
            price=3,
            variable_cost=1,
            fixed_cost=12,
            opening_cash=20,
            periods=2,
            startup_costs=[{"name": "Desk", "amount": 4}],
        )
        out = calc(
            "scenario_comparison",
            period="month",
            currency="USD",
            scenarios=[s, dict(s, name="Low", units=5)],
        )
        self.assertEqual(
            [c["value"] for c in out["calculations"] if c["name"].endswith("ending_cash")], ["32", "12"]
        )
        self.assertEqual(out["calculations"][-1]["value"], "10")
