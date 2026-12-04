import unittest

import numpy as np
import pandas as pd
from scipy import stats

from quantum.schemas import TaskError
from quantum.stats import inference as inf
from quantum.stats.regression import ols

from ..helpers import dataset, state, texts, tool


class InferenceTests(unittest.TestCase):
    def test_welch_matches_manual_formula(self):
        rng = np.random.default_rng(1)
        a, b = rng.normal(10, 2, 40), rng.normal(11, 3, 35)
        r = inf.compare_two(a, b, ("a", "b"), method="t")
        va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
        t = (a.mean() - b.mean()) / np.sqrt(va + vb)
        df = (va + vb) ** 2 / (va**2 / (len(a) - 1) + vb**2 / (len(b) - 1))
        self.assertAlmostEqual(r["statistic"], t, places=10)
        self.assertAlmostEqual(r["p_value"], 2 * stats.t.sf(abs(t), df), places=10)
        self.assertAlmostEqual(r["df"], df, places=8)
        self.assertEqual(r["test"], "Welch's two-sample t-test")
        lo, hi = r["confidence_interval"]["low"], r["confidence_interval"]["high"]
        half = stats.t.ppf(0.975, df) * np.sqrt(va + vb)
        self.assertAlmostEqual(lo, a.mean() - b.mean() - half, places=8)
        self.assertAlmostEqual(hi, a.mean() - b.mean() + half, places=8)

    def test_nonparametric_chosen_for_small_skewed_samples(self):
        a = np.array([1, 1, 1, 2, 1, 1, 50, 1, 1, 2.0])
        b = np.array([3, 4, 3, 5, 4, 3, 4, 90, 3, 4.0])
        r = inf.compare_two(a, b, ("a", "b"))
        self.assertEqual(r["test"], "Mann-Whitney U test")
        self.assertAlmostEqual(r["p_value"], stats.mannwhitneyu(a, b, alternative="two-sided").pvalue)

    def test_paired_and_anova(self):
        rng = np.random.default_rng(2)
        before = rng.normal(100, 10, 30)
        after = before + rng.normal(2, 1, 30)
        r = inf.compare_two(before, after, ("before", "after"), paired=True)
        self.assertEqual(r["test"], "paired t-test")
        self.assertAlmostEqual(r["p_value"], stats.ttest_rel(before, after).pvalue)
        groups = {"x": rng.normal(0, 1, 40), "y": rng.normal(0.5, 1, 40), "z": rng.normal(1, 1, 40)}
        a = inf.compare_many(groups)
        self.assertIn("ANOVA", a["test"])
        self.assertTrue(a["reject_null"])
        self.assertIn("post_hoc", a)
        ss_b = sum(len(v) * (v.mean() - np.concatenate(list(groups.values())).mean()) ** 2 for v in groups.values())
        allv = np.concatenate(list(groups.values()))
        self.assertAlmostEqual(a["effect_size"]["value"], ss_b / ((allv - allv.mean()) ** 2).sum(), places=10)

    def test_chi_square_and_fisher(self):
        table = [[20, 30], [40, 10]]
        r = inf.independence(table, ["r1", "r2"], ["c1", "c2"])
        expected = np.outer([50, 50], [60, 40]) / 100
        self.assertEqual(r["expected"], expected.tolist())
        self.assertAlmostEqual(r["p_value"], stats.chi2_contingency(table).pvalue)
        n = 100
        v = np.sqrt(stats.chi2_contingency(table).statistic / n)
        self.assertAlmostEqual(r["effect_size"]["value"], v)
        small = inf.independence([[3, 1], [1, 3]], ["a", "b"], ["c", "d"])
        self.assertEqual(small["test"], "Fisher's exact test")

    def test_correlation_states_no_causation(self):
        rng = np.random.default_rng(4)
        x = rng.normal(size=80)
        y = x + rng.normal(size=80)
        r = inf.correlation_test(x, y, ("x", "y"))
        self.assertIn("does not show that one causes the other", r["causation_note"])
        self.assertEqual(r["test"], "Pearson correlation test")
        self.assertAlmostEqual(r["statistic"], stats.pearsonr(x, y).statistic, places=12)
        self.assertAlmostEqual(r["p_value"], stats.pearsonr(x, y).pvalue, places=12)

    def test_wilson_published_value(self):
        lo, hi = inf.wilson(8, 10)
        self.assertAlmostEqual(lo, 0.4902, places=4)
        self.assertAlmostEqual(hi, 0.9433, places=4)

    def test_multiple_comparison_corrections_hand_computed(self):
        p = [0.01, 0.04, 0.03, 0.005]
        self.assertEqual([round(v, 10) for v in inf.adjust_pvalues(p, "holm")["adjusted"]], [0.03, 0.06, 0.06, 0.02])
        self.assertEqual([round(v, 10) for v in inf.adjust_pvalues(p, "benjamini_hochberg")["adjusted"]], [0.02, 0.04, 0.04, 0.02])
        self.assertEqual([round(v, 10) for v in inf.adjust_pvalues(p, "bonferroni")["adjusted"]], [0.04, 0.16, 0.12, 0.02])

    def test_power_matches_cohen_table(self):
        self.assertEqual(inf.power_two_sample(effect_size=0.5, power=0.8)["n_per_group"], 64)
        self.assertEqual(inf.power_two_sample(effect_size=0.8, power=0.8)["n_per_group"], 26)
        self.assertAlmostEqual(inf.power_two_sample(effect_size=0.5, n_per_group=64)["power"], 0.8015, places=3)
        mde = inf.power_two_sample(n_per_group=64, power=0.8)["minimum_detectable_effect"]
        self.assertAlmostEqual(mde, 0.5, delta=0.01)
        # Cohen (1988) table 6.4.1: h = 0.2, alpha 0.05 two-sided, power 0.80 -> n = 392 per group.
        p2 = np.sin((2 * np.arcsin(np.sqrt(0.5)) + 0.2) / 2) ** 2
        self.assertIn(inf.power_two_proportions(0.5, float(p2))["n_per_group"], {392, 393})
        # Classical pooled-variance formula (Fleiss) for 10% vs 12%: about 3841 per group.
        p1, q = 0.10, 0.12
        pbar = (p1 + q) / 2
        za, zb = stats.norm.ppf(0.975), stats.norm.ppf(0.8)
        fleiss = (za * np.sqrt(2 * pbar * (1 - pbar)) + zb * np.sqrt(p1 * (1 - p1) + q * (1 - q))) ** 2 / (p1 - q) ** 2
        self.assertAlmostEqual(inf.power_two_proportions(p1, q)["n_per_group"] / fleiss, 1.0, delta=0.01)

    def test_bootstrap_reproducible_and_covers_mean(self):
        x = np.random.default_rng(9).exponential(2.0, 200)
        a, b = inf.bootstrap_ci(x, "mean", seed=3), inf.bootstrap_ci(x, "mean", seed=3)
        self.assertEqual((a["low"], a["high"]), (b["low"], b["high"]))
        self.assertLess(a["low"], x.mean())
        self.assertGreater(a["high"], x.mean())

    def test_one_sample_and_proportion(self):
        x = np.random.default_rng(0).normal(5.3, 1, 50)
        r = inf.one_sample(x, 5)
        self.assertAlmostEqual(r["p_value"], stats.ttest_1samp(x, 5).pvalue)
        p = inf.proportion_test(30, 100, 0.2)
        self.assertAlmostEqual(p["p_value"], stats.binomtest(30, 100, 0.2).pvalue)

    def test_interpretation_language(self):
        r = inf.compare_two(np.arange(30.0), np.arange(30.0) + 0.1, ("a", "b"), method="t")
        self.assertIn("not evidence that there is no effect", r["interpretation"])
        r2 = inf.compare_two(np.arange(100.0), np.arange(100.0) + 50, ("a", "b"), method="t")
        self.assertIn("not the probability that the null hypothesis is true", r2["interpretation"])

    def test_tool_from_dataset(self):
        rng = np.random.default_rng(7)
        df = pd.DataFrame({"g": ["a"] * 40 + ["b"] * 40, "v": np.r_[rng.normal(0, 1, 40), rng.normal(1, 1, 40)]})
        out = tool("hypothesis_test", {"operation": "compare_groups", "dataset": "main", "outcome": "v", "group": "g"}, state({"m": dataset(df)}))
        self.assertIn("Welch", texts(out))
        self.assertIn("Hedges' g", texts(out))


class SelectionTests(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(inf.select_test("difference", "continuous", 2)["operation"], "compare_two")
        self.assertTrue(inf.select_test("difference", "continuous", 2, paired=True)["paired"])
        self.assertEqual(inf.select_test("difference", "continuous", 4)["operation"], "compare_many")
        self.assertEqual(inf.select_test("association", "categorical")["operation"], "independence")
        self.assertEqual(inf.select_test("association", "continuous")["operation"], "correlation")
        self.assertEqual(inf.select_test("prediction", "continuous")["operation"], "regression")
        with self.assertRaises(TaskError):
            inf.select_test("magic", "continuous")

    def test_infer_from_dataset(self):
        df = pd.DataFrame({"g": ["a", "b", "c"] * 20, "v": np.arange(60.0)})
        out = tool("statistical_test_selector", {"dataset": "main", "outcome": "v", "group": "g"}, state({"m": dataset(df)}))
        self.assertIn("ANOVA", out["meta"]["recommendation"]["test"])


class RegressionTests(unittest.TestCase):
    def test_simple_regression_matches_linregress(self):
        rng = np.random.default_rng(11)
        x = rng.normal(size=60)
        y = 2.5 * x + 1 + rng.normal(size=60)
        r = ols(pd.DataFrame({"x": x, "y": y}), "y", ["x"], {"x": "numeric", "y": "numeric"})
        lr = stats.linregress(x, y)
        coef = r["coefficients"][1]
        self.assertAlmostEqual(coef["estimate"], lr.slope, places=10)
        self.assertAlmostEqual(coef["std_error"], lr.stderr, places=10)
        self.assertAlmostEqual(coef["p_value"], lr.pvalue, places=10)
        self.assertAlmostEqual(r["coefficients"][0]["estimate"], lr.intercept, places=10)
        self.assertAlmostEqual(r["r_squared"], lr.rvalue**2, places=10)

    def test_categorical_dummies_and_diagnostics(self):
        rng = np.random.default_rng(12)
        n = 120
        g = rng.choice(["a", "b", "c"], n)
        x = rng.normal(size=n)
        y = 1 + 2 * x + np.select([g == "b", g == "c"], [3, -1], 0) + rng.normal(size=n)
        r = ols(pd.DataFrame({"x": x, "g": g, "y": y}), "y", ["x", "g"], {"x": "numeric", "g": "categorical", "y": "numeric"})
        terms = {c["term"]: c["estimate"] for c in r["coefficients"]}
        self.assertAlmostEqual(terms["g[b] vs a"], 3, delta=0.6)
        self.assertAlmostEqual(terms["g[c] vs a"], -1, delta=0.6)
        self.assertIn("heteroscedasticity", r["diagnostics"])
        self.assertTrue(all(v["vif"] < 10 for v in r["diagnostics"]["vif"]))

    def test_multicollinearity_flagged(self):
        rng = np.random.default_rng(13)
        x = rng.normal(size=80)
        df = pd.DataFrame({"x": x, "x2": x + rng.normal(0, 0.01, 80), "y": x + rng.normal(size=80)})
        r = ols(df, "y", ["x", "x2"], {"x": "numeric", "x2": "numeric", "y": "numeric"})
        self.assertIn("x", r["diagnostics"]["multicollinearity_flag"])


if __name__ == "__main__":
    unittest.main()
