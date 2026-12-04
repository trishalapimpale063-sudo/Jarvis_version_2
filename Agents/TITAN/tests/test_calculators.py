import unittest
from decimal import Decimal

from titan.schemas import TaskError
from titan.tools.contracts import check_schema
from titan.tools.registry import REGISTRY

from .helpers import calc, checks, context, texts, tool


def q(value, basis="user_assumption", citation=None):
    out = {"value": value, "basis": basis}
    if citation:
        out["citation"] = citation
    return out


class BusinessMathTests(unittest.TestCase):
    def test_margins_and_break_even(self):
        out = tool("business_calculator", {"operation": "gross_margin", "currency": "INR", "revenue": "500", "cogs": "300"})
        self.assertEqual(calc(out, "gross_profit"), "200")
        self.assertEqual(calc(out, "gross_margin"), "40")
        out = tool("business_calculator", {"operation": "contribution_margin", "currency": "USD", "price": 50, "variable_cost": 20})
        self.assertEqual(calc(out, "contribution_margin"), "60")
        out = tool("business_calculator", {"operation": "break_even", "currency": "INR", "price": "100", "variable_cost": "40", "fixed_cost": "1000"})
        self.assertEqual(calc(out, "break_even_units"), "17")
        self.assertEqual(calc(out, "break_even_revenue"), "1700")
        self.assertIn("whole_unit_threshold", checks(out, "passed"))
        out = tool("business_calculator", {"operation": "break_even", "currency": "INR", "price": "40", "variable_cost": "40", "fixed_cost": "1000"})
        self.assertIn("No positive sales volume", texts(out))

    def test_growth_cagr_share_scenarios(self):
        out = tool("business_calculator", {"operation": "growth_rate", "old": "200", "new": "250"})
        self.assertEqual(calc(out, "growth_rate"), "25")
        out = tool("business_calculator", {"operation": "cagr", "start": "100", "end": "121", "periods": 2, "period": "year"})
        self.assertEqual(Decimal(calc(out, "compound_growth_rate")).quantize(Decimal("0.0001")), Decimal("10.0000"))
        self.assertIn("compound_identity", checks(out, "passed"))
        out = tool("business_calculator", {"operation": "market_share", "company_value": "50", "market_value": "1000", "unit": "INR"})
        self.assertEqual(calc(out, "market_share"), "5")
        out = tool(
            "business_calculator",
            {"operation": "revenue_scenarios", "currency": "INR", "period": "month", "scenarios": [{"name": "low", "customers": 10, "price": "1000"}, {"name": "high", "customers": 30, "price": "1000", "purchases_per_customer": "2"}]},
        )
        self.assertEqual(calc(out, "low / revenue"), "10000")
        self.assertEqual(calc(out, "high / revenue"), "60000")
        self.assertEqual(calc(out, "revenue_spread"), "50000")
        self.assertTrue(all(c["basis"] == "hypothetical" for c in out["calculations"]))

    def test_invalid_inputs_rejected(self):
        for inputs, code in [
            ({"operation": "growth_rate", "old": "0", "new": "5"}, "denominator"),
            ({"operation": "gross_margin", "currency": "INR", "revenue": "0", "cogs": "1"}, "denominator"),
            ({"operation": "market_share", "company_value": "2000", "market_value": "1000", "unit": "INR"}, "inconsistent_inputs"),
            ({"operation": "cagr", "start": "0", "end": "5", "periods": 1, "period": "year"}, "denominator"),
        ]:
            with self.subTest(inputs=inputs), self.assertRaises(TaskError) as cm:
                tool("business_calculator", inputs)
            self.assertEqual(cm.exception.code, code)
        with self.assertRaises(TaskError) as cm:
            check_schema({"operation": "gross_margin", "currency": "XYZ", "revenue": "1", "cogs": "1"}, REGISTRY["business_calculator"].inputs)
        self.assertEqual(cm.exception.code, "invalid_inputs")
        with self.assertRaises(TaskError) as cm:
            check_schema({"operation": "gross_margin", "currency": "INR", "revenue": "1"}, REGISTRY["business_calculator"].inputs)
        self.assertEqual(cm.exception.code, "missing_inputs")

    def test_scenario_comparison(self):
        out = tool(
            "business_calculator",
            {
                "operation": "scenario_comparison",
                "metrics": [{"name": "profit", "unit": "INR", "higher_is_better": True}, {"name": "risk", "unit": "score", "higher_is_better": False}],
                "scenarios": [{"name": "A", "values": {"profit": 10, "risk": 5}}, {"name": "B", "values": {"profit": 8, "risk": 2}}],
            },
        )
        self.assertIn("No scenario dominates", texts(out))


class MarketingTests(unittest.TestCase):
    def test_core_metrics(self):
        self.assertEqual(calc(tool("marketing_metric_calculator", {"operation": "conversion_rate", "conversions": 40, "visitors": 2000}), "conversion_rate"), "2")
        self.assertEqual(calc(tool("marketing_metric_calculator", {"operation": "cac", "currency": "INR", "acquisition_spend": "50000", "new_customers": 25}), "customer_acquisition_cost"), "2000")
        out = tool("marketing_metric_calculator", {"operation": "ltv", "currency": "INR", "period": "month", "arpu": "1000", "gross_margin_pct": "80", "churn_pct": "5"})
        self.assertEqual(calc(out, "expected_lifetime"), "20")
        self.assertEqual(calc(out, "customer_lifetime_value"), "16000")
        out = tool("marketing_metric_calculator", {"operation": "ltv_cac", "currency": "INR", "ltv": "1500", "cac": "2000", "arpu": "500", "gross_margin_pct": "50", "period": "month"})
        self.assertEqual(calc(out, "ltv_to_cac"), "0.75")
        self.assertEqual(calc(out, "cac_payback"), "8")
        self.assertTrue(any("loses money" in r for r in out["risks"]))
        out = tool("marketing_metric_calculator", {"operation": "churn_rate", "period": "month", "customers_start": 200, "customers_lost": 10})
        self.assertEqual((calc(out, "churn_rate"), calc(out, "retention_rate")), ("5", "95"))
        out = tool("marketing_metric_calculator", {"operation": "retention_rate", "period": "month", "customers_start": 100, "customers_end": 110, "new_customers": 20})
        self.assertEqual(calc(out, "retention_rate"), "90")
        out = tool("marketing_metric_calculator", {"operation": "roas", "currency": "INR", "attributed_revenue": "30000", "ad_spend": "10000", "gross_margin_pct": "25"})
        self.assertEqual((calc(out, "roas"), calc(out, "break_even_roas")), ("3", "4"))
        self.assertTrue(any("below the break-even" in r for r in out["risks"]))
        self.assertTrue(out["assumptions"][0].startswith("Definition:"))

    def test_funnel_sample_size_channels(self):
        out = tool("marketing_metric_calculator", {"operation": "funnel", "stages": [{"name": "visit", "count": 1000}, {"name": "signup", "count": 100}, {"name": "paid", "count": 10}]})
        self.assertEqual(calc(out, "overall_conversion"), "1")
        out = tool("marketing_metric_calculator", {"operation": "funnel", "stages": [{"name": "visit", "count": 10}, {"name": "signup", "count": 12}]})
        self.assertIn("funnel_monotonic", checks(out, "failed"))
        out = tool(
            "marketing_metric_calculator",
            {"operation": "ab_test_sample_size", "baseline_rate_pct": "10", "minimum_detectable_effect": "2", "effect_type": "absolute_points", "alpha": "0.05", "power": "0.80", "weekly_visitors": "2000"},
        )
        self.assertEqual(calc(out, "sample_size_per_variant"), "3839")
        self.assertEqual(calc(out, "test_duration"), "4")
        out = tool(
            "marketing_metric_calculator",
            {"operation": "channel_comparison", "currency": "INR", "channels": [{"name": "ads", "spend": "10000", "leads": 100, "customers": 5}, {"name": "outreach", "spend": "2000", "leads": 20, "customers": 4}]},
        )
        self.assertEqual(calc(out, "outreach / cac"), "500")
        self.assertIn("sample_size", checks(out, "qualified"))

    def test_metric_validation(self):
        for inputs in [
            {"operation": "conversion_rate", "conversions": 30, "visitors": 20},
            {"operation": "ltv", "currency": "INR", "period": "month", "arpu": "10", "gross_margin_pct": "50", "churn_pct": "0"},
            {"operation": "churn_rate", "period": "month", "customers_start": 10, "customers_lost": 11},
            {"operation": "ltv", "currency": "INR", "period": "month", "arpu": "10", "gross_margin_pct": "150", "churn_pct": "5"},
        ]:
            with self.subTest(inputs=inputs), self.assertRaises(TaskError):
                tool("marketing_metric_calculator", inputs)


class PricingTests(unittest.TestCase):
    def test_cost_value_discount_freemium(self):
        out = tool("pricing_scenario_calculator", {"operation": "cost_plus", "unit_cost": "100", "markup_pct": "50", "currency": "INR"})
        self.assertEqual(calc(out, "cost_plus_price"), "150")
        self.assertEqual(Decimal(calc(out, "gross_margin_at_price")).quantize(Decimal("0.01")), Decimal("33.33"))
        out = tool(
            "pricing_scenario_calculator",
            {"operation": "value_based", "currency": "INR", "reference_price": {"value": "1000", "basis": "cited", "citation": {"name": "Competitor list", "url": "https://example.com/p", "date": "2026-11-01"}}, "differentiation_value": {"value": "500", "basis": "user_assumption"}, "capture_low_pct": "20", "capture_high_pct": "60"},
        )
        self.assertEqual((calc(out, "value_price_low"), calc(out, "value_price_high"), calc(out, "economic_value_to_customer")), ("1100", "1300", "1500"))
        self.assertEqual(out["calculations"][0]["basis"], "hypothetical")
        out = tool("pricing_scenario_calculator", {"operation": "discount", "price": "100", "unit_variable_cost": "60", "discount_pct": "10"})
        self.assertEqual(calc(out, "required_volume_increase"), "33.333333333333")
        out = tool("pricing_scenario_calculator", {"operation": "discount", "price": "100", "unit_variable_cost": "95", "discount_pct": "10"})
        self.assertIn("No volume increase", texts(out))
        out = tool(
            "pricing_scenario_calculator",
            {"operation": "freemium", "currency": "INR", "period": "month", "free_users": 1000, "conversion_pct": "2", "price": "500", "cost_per_free_user": "5", "cost_per_paid_user": "50"},
        )
        self.assertEqual(calc(out, "paid_revenue"), "10000")
        self.assertEqual(calc(out, "serving_cost"), "5900")
        self.assertEqual(Decimal(calc(out, "break_even_conversion")).quantize(Decimal("0.0001")), Decimal("1.0989"))  # 5 / (500 - 50 + 5)

    def test_competitor_prices_staleness_and_currency(self):
        out = tool(
            "pricing_scenario_calculator",
            {
                "operation": "competitor_based",
                "currency": "INR",
                "period": "month",
                "observations": [
                    {"name": "A", "amount": "1000", "currency": "INR", "period": "month", "observed_on": "2026-11-20", "url": "https://a.example/pricing"},
                    {"name": "B", "amount": "3000", "currency": "INR", "period": "month", "observed_on": "2026-01-01"},
                    {"name": "C", "amount": "20", "currency": "USD", "period": "month", "observed_on": "2026-11-20"},
                ],
                "our_price": "2500",
            },
            context(max_age_days=90),
        )
        self.assertEqual(calc(out, "competitor_median"), "2000")
        self.assertIn("stale_price", checks(out, "qualified"))
        self.assertIn("price_source", checks(out, "qualified"))
        self.assertTrue(any("Excluded C" in x for x in out["limitations"]))
        self.assertIn("optimal price cannot be established", " ".join(out["limitations"]))

    def test_tiers_sensitivity_and_wtp(self):
        out = tool(
            "pricing_scenario_calculator",
            {"operation": "tiered", "currency": "INR", "period": "month", "tiers": [{"name": "basic", "price": "500", "unit_cost": "100", "mix_pct": "70"}, {"name": "pro", "price": "1500", "unit_cost": "300", "mix_pct": "30"}]},
        )
        self.assertEqual(calc(out, "blended_revenue_per_customer"), "800")
        with self.assertRaises(TaskError):
            tool("pricing_scenario_calculator", {"operation": "tiered", "currency": "INR", "period": "month", "tiers": [{"name": "a", "price": "1", "unit_cost": "0", "mix_pct": "50"}, {"name": "b", "price": "2", "unit_cost": "0", "mix_pct": "40"}]})
        out = tool(
            "pricing_scenario_calculator",
            {"operation": "sensitivity", "currency": "INR", "period": "month", "unit_variable_cost": "40", "fixed_cost": "6000", "price_points": [{"price": "100"}, {"price": "120", "expected_units": {"value": "90", "basis": "illustrative"}}]},
        )
        self.assertEqual(calc(out, "price 100 / break_even_units"), "100")
        self.assertEqual(calc(out, "price 120 / operating_profit"), "1200")
        out = tool("pricing_scenario_calculator", {"operation": "wtp_evidence", "entries": [{"amount": "500", "currency": "INR", "source": "survey", "count": 40}]})
        self.assertIn("No behavioural evidence", texts(out))
        out = tool("pricing_scenario_calculator", {"operation": "wtp_evidence", "entries": [{"amount": "400", "currency": "INR", "period": "month", "source": "paid", "count": 3}]})
        self.assertEqual(calc(out, "median_paid_price_month"), "400")


class MarketSizingTests(unittest.TestCase):
    SCOPE = {"currency": "INR", "geography": "Pune", "reference_date": "2026-11-01", "period": "year"}

    def test_top_down_with_claim_mismatch(self):
        out = tool(
            "market_sizing_calculator",
            {**self.SCOPE, "operation": "top_down", "total_market": q("1000000", "cited", {"name": "Industry body report", "date": "2026-06-01"}), "serviceable_pct": q("20"), "obtainable_pct": q("10"), "claimed_som": "50000"},
        )
        self.assertEqual((calc(out, "tam"), calc(out, "sam"), calc(out, "som")), ("1000000", "200000", "20000"))
        self.assertIn("claimed_som", checks(out, "failed"))
        self.assertIn("obtainable_share", checks(out, "qualified"))
        self.assertIn("[Assumption]", texts(out))
        self.assertEqual(out["calculations"][2]["basis"], "hypothetical")

    def test_bottom_up_and_missing_citation(self):
        out = tool(
            "market_sizing_calculator",
            {
                **self.SCOPE,
                "operation": "bottom_up",
                "segments": [
                    {"name": "clinics", "customers": q("400", "cited"), "purchases_per_period": q("1"), "price": q("25000"), "serviceable": True},
                    {"name": "hospitals", "customers": q("50"), "purchases_per_period": q("1"), "price": q("200000"), "serviceable": False},
                ],
                "obtainable_pct": q("5"),
                "claimed_tam": "20000000",
            },
        )
        self.assertEqual((calc(out, "tam"), calc(out, "sam"), calc(out, "som")), ("20000000", "10000000", "500000"))
        self.assertIn("missing_citation", checks(out, "failed"))
        self.assertIn("claimed_tam", checks(out, "passed"))

    def test_scenarios(self):
        out = tool(
            "market_sizing_calculator",
            {
                **self.SCOPE,
                "operation": "scenario",
                "scenarios": [
                    {"name": "low", "total_market": q("1000"), "serviceable_pct": q("10"), "obtainable_pct": q("1")},
                    {"name": "high", "total_market": q("2000"), "serviceable_pct": q("20"), "obtainable_pct": q("2")},
                ],
            },
        )
        self.assertEqual(calc(out, "som_range"), "7")
        self.assertIn("sensitivity", texts(out))


class ProductTests(unittest.TestCase):
    def test_rice_ice(self):
        out = tool(
            "product_prioritization_calculator",
            {
                "operation": "rice",
                "reach_unit": "users per quarter",
                "effort_unit": "person-months",
                "features": [
                    {"name": "voice", "reach": 500, "impact": 2, "confidence_pct": 80, "effort": 2, "estimate_basis": "measured"},
                    {"name": "calendar", "reach": 800, "impact": 1, "confidence_pct": 50, "effort": 1, "estimate_basis": "illustrative"},
                ],
            },
        )
        self.assertEqual((calc(out, "voice / rice"), calc(out, "calendar / rice")), ("400", "400"))
        self.assertIn("close_ranking", checks(out, "qualified"))
        self.assertTrue(any("illustrative" in a for a in out["assumptions"]))
        out = tool("product_prioritization_calculator", {"operation": "ice", "features": [{"name": "a", "impact": 8, "confidence": 5, "ease": 4}]})
        self.assertEqual(calc(out, "a / ice"), "160")
        with self.assertRaises(TaskError):
            tool("product_prioritization_calculator", {"operation": "rice", "reach_unit": "u", "effort_unit": "hours", "features": [{"name": "x", "reach": 1, "impact": 1, "confidence_pct": 50, "effort": 0, "estimate_basis": "measured"}]})

    def test_moscow_matrix_positioning(self):
        out = tool(
            "product_prioritization_calculator",
            {"operation": "moscow", "items": [{"name": "login", "category": "must", "effort": 7}, {"name": "themes", "category": "could", "effort": 3}, {"name": "ai", "category": "wont", "effort": 50}]},
        )
        self.assertEqual(calc(out, "must_have_effort_share"), "70")
        self.assertIn("must_have_share", checks(out, "qualified"))
        out = tool("product_prioritization_calculator", {"operation": "impact_effort", "items": [{"name": "a", "impact": 5, "effort": 1}, {"name": "b", "impact": 1, "effort": 5}]})
        self.assertIn("Quick Wins: a", texts(out))
        self.assertIn("Low-Value Effort: b", texts(out))
        out = tool(
            "product_prioritization_calculator",
            {"operation": "positioning", "target_customer": "solo founders", "need": "need a website fast", "product": "SiteKit", "category": "website service", "benefit": "AI-powered and easy to use", "alternative": "freelancers", "differentiator": "is cheaper"},
        )
        self.assertIn("generic_positioning", checks(out, "qualified"))
        self.assertIn("No proof point", texts(out))


if __name__ == "__main__":
    unittest.main()
