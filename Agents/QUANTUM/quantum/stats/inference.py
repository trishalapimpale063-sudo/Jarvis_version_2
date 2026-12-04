"""Hypothesis tests, effect sizes, confidence intervals, bootstrap, multiple comparisons, power.

Every test result carries: research question, hypotheses, the test and why it was chosen,
assumption checks, statistic, p-value, effect size with interpretation, a confidence
interval where defined, and limitations. Interpretation rules (reports/STATISTICAL_VALIDATION.md):
 - a p-value is P(data at least this extreme | H0), never P(H0 | data);
 - "not significant" means the data are compatible with no effect, not that there is none;
 - statistical significance is not practical significance, so effect sizes are always reported;
 - observational association is never described as causation.
"""

from typing import Any

import numpy as np
from scipy import stats

from ..schemas import TaskError

ALPHA = 0.05


def _clean(x: Any) -> np.ndarray:
    a = np.asarray(x, dtype=float)
    return a[np.isfinite(a)]


def normality(x: np.ndarray) -> dict:
    n = len(x)
    if n < 3:
        return {"test": "shapiro_wilk", "n": n, "p_value": None, "normal": None, "note": "too few values to assess"}
    if np.ptp(x) == 0:
        return {"test": "shapiro_wilk", "n": n, "p_value": None, "normal": False, "note": "constant values"}
    sample = x if n <= 5000 else np.random.default_rng(0).choice(x, 5000, replace=False)
    r = stats.shapiro(sample)
    note = "n >= 30: t-procedures are reasonably robust to non-normality (central limit theorem) unless skew is extreme" if n >= 30 else None
    return {"test": "shapiro_wilk", "n": n, "statistic": float(r.statistic), "p_value": float(r.pvalue), "normal": bool(r.pvalue >= ALPHA), "skewness": float(stats.skew(x, bias=False)) if n > 2 else None, "note": note}


def _approx_normal(checks: list[dict]) -> bool:
    return all(c["normal"] or (c["n"] >= 30 and abs(c.get("skewness") or 0) < 2) for c in checks if c["normal"] is not None)


def cohen_d(a: np.ndarray, b: np.ndarray) -> dict:
    na, nb = len(a), len(b)
    sp = np.sqrt(((na - 1) * a.var(ddof=1) + (nb - 1) * b.var(ddof=1)) / (na + nb - 2))
    d = (a.mean() - b.mean()) / sp if sp > 0 else 0.0
    g = d * (1 - 3 / (4 * (na + nb) - 9))
    return {"name": "Hedges' g (bias-corrected Cohen's d)", "value": float(g), "cohen_d": float(d), "magnitude": magnitude(abs(g), (0.2, 0.5, 0.8))}


def magnitude(v: float, cuts: tuple[float, float, float]) -> str:
    return "negligible" if v < cuts[0] else "small" if v < cuts[1] else "medium" if v < cuts[2] else "large"


def mean_ci(x: np.ndarray, level: float = 0.95) -> list[float] | None:
    if len(x) < 2:
        return None
    se = x.std(ddof=1) / np.sqrt(len(x))
    t = stats.t.ppf(0.5 + level / 2, len(x) - 1)
    return [float(x.mean() - t * se), float(x.mean() + t * se)]


def wilson(k: int, n: int, level: float = 0.95) -> list[float] | None:
    if n == 0:
        return None
    z = stats.norm.ppf(0.5 + level / 2)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [float(max(0.0, centre - half)), float(min(1.0, centre + half))]


def result(question: str, h0: str, h1: str, test: str, why: str, statistic: float, p: float, effect: dict | None, ci: dict | None, checks: list[dict], n: dict, extra: dict | None = None, alpha: float = ALPHA) -> dict:
    significant = bool(p < alpha)
    return {
        "question": question,
        "null_hypothesis": h0,
        "alternative_hypothesis": h1,
        "test": test,
        "test_reason": why,
        "statistic": float(statistic),
        "p_value": float(p),
        "alpha": alpha,
        "reject_null": significant,
        "effect_size": effect,
        "confidence_interval": ci,
        "assumption_checks": checks,
        "n": n,
        "interpretation": interpret(significant, p, alpha, effect),
        **(extra or {}),
    }


def interpret(significant: bool, p: float, alpha: float, effect: dict | None) -> str:
    size = f" The estimated effect is {effect['magnitude']} ({effect['name']} = {effect['value']:.3g})." if effect and effect.get("magnitude") else ""
    if significant:
        return (f"p = {p:.4g} < {alpha}: data this extreme would be unusual if the null hypothesis were true, so it is rejected at the {alpha} level."
                f"{size} The p-value is not the probability that the null hypothesis is true, and significance alone does not show the effect matters in practice.")
    return (f"p = {p:.4g} >= {alpha}: the data are compatible with the null hypothesis. This is not evidence that there is no effect; "
            f"the study may be underpowered.{size}")


# --------------------------------------------------------------------------- two-group comparison


def compare_two(a: Any, b: Any, labels: tuple[str, str] = ("group A", "group B"), paired: bool = False, measure: str = "value", method: str = "auto", alpha: float = ALPHA) -> dict:
    a, b = _clean(a), _clean(b)
    if paired:
        if len(a) != len(b):
            raise TaskError("invalid_inputs", "Paired comparison needs the same number of observations in both samples.")
        d = a - b
        if len(d) < 3:
            raise TaskError("insufficient_data", "At least 3 pairs are needed.")
        check = normality(d)
        use_t = method == "t" or (method == "auto" and _approx_normal([check]))
        q = f"Does mean {measure} differ between {labels[0]} and {labels[1]} (paired)?"
        if use_t:
            r = stats.ttest_rel(a, b)
            dz = d.mean() / d.std(ddof=1) if d.std(ddof=1) > 0 else 0.0
            ci = r.confidence_interval(1 - alpha)
            return result(q, "mean difference = 0", "mean difference != 0", "paired t-test", "paired observations; differences approximately normal (or n >= 30)", r.statistic, r.pvalue,
                          {"name": "Cohen's dz", "value": float(dz), "magnitude": magnitude(abs(dz), (0.2, 0.5, 0.8))},
                          {"parameter": "mean difference", "estimate": float(d.mean()), "level": 1 - alpha, "low": float(ci.low), "high": float(ci.high)}, [check], {"pairs": len(d)}, alpha=alpha)
        r = stats.wilcoxon(a, b)
        n = len(d[d != 0])
        rbc = 1 - 2 * r.statistic / (n * (n + 1) / 2) if n else 0.0
        return result(q, "differences are symmetric about 0", "differences are not centred at 0", "Wilcoxon signed-rank test", "paired observations; differences not approximately normal", r.statistic, r.pvalue,
                      {"name": "matched-pairs rank-biserial correlation", "value": float(rbc), "magnitude": magnitude(abs(rbc), (0.1, 0.3, 0.5))},
                      {"parameter": "median difference", "estimate": float(np.median(d))}, [check], {"pairs": len(d)}, alpha=alpha)
    if len(a) < 2 or len(b) < 2:
        raise TaskError("insufficient_data", "Each group needs at least 2 observations.")
    checks = [normality(a), normality(b)]
    lev = stats.levene(a, b)
    checks.append({"test": "levene", "p_value": float(lev.pvalue), "equal_variances": bool(lev.pvalue >= alpha), "note": "Welch's test does not assume equal variances"})
    use_t = method == "t" or (method == "auto" and _approx_normal(checks[:2]))
    q = f"Does {measure} differ between {labels[0]} and {labels[1]}?"
    if use_t:
        r = stats.ttest_ind(a, b, equal_var=False)
        ci = r.confidence_interval(1 - alpha)
        return result(q, f"mean {measure} is equal in both groups", "means differ", "Welch's two-sample t-test", "independent groups; approximately normal or n >= 30 per group; unequal variances allowed",
                      r.statistic, r.pvalue, cohen_d(a, b), {"parameter": f"mean({labels[0]}) - mean({labels[1]})", "estimate": float(a.mean() - b.mean()), "level": 1 - alpha, "low": float(ci.low), "high": float(ci.high)},
                      checks, {labels[0]: len(a), labels[1]: len(b)}, {"means": {labels[0]: float(a.mean()), labels[1]: float(b.mean())}, "df": float(r.df)}, alpha=alpha)
    r = stats.mannwhitneyu(a, b, alternative="two-sided")
    rbc = 1 - 2 * r.statistic / (len(a) * len(b))
    hl = float(np.median(np.subtract.outer(a, b))) if len(a) * len(b) <= 4_000_000 else None
    return result(q, f"the distributions of {measure} are identical", f"one group tends to have larger {measure}", "Mann-Whitney U test", "independent groups; normality doubtful with small samples or strong skew",
                  r.statistic, r.pvalue, {"name": "rank-biserial correlation", "value": float(-rbc), "magnitude": magnitude(abs(rbc), (0.1, 0.3, 0.5))},
                  {"parameter": "Hodges-Lehmann shift estimate", "estimate": hl}, checks, {labels[0]: len(a), labels[1]: len(b)}, {"medians": {labels[0]: float(np.median(a)), labels[1]: float(np.median(b))}}, alpha=alpha)


def compare_many(groups: dict[str, Any], measure: str = "value", method: str = "auto", alpha: float = ALPHA) -> dict:
    data = {k: _clean(v) for k, v in groups.items()}
    data = {k: v for k, v in data.items() if len(v) >= 2}
    if len(data) < 3:
        raise TaskError("insufficient_data", "Comparing several groups needs at least 3 groups with 2+ observations each (use compare_two for two).")
    vals = list(data.values())
    checks = [normality(v) | {"group": k} for k, v in data.items()]
    lev = stats.levene(*vals)
    checks.append({"test": "levene", "p_value": float(lev.pvalue), "equal_variances": bool(lev.pvalue >= alpha)})
    n_total = sum(len(v) for v in vals)
    grand = np.concatenate(vals)
    q = f"Does mean {measure} differ across {len(data)} groups?"
    if method == "anova" or (method == "auto" and _approx_normal(checks[:-1])):
        r = stats.f_oneway(*vals, equal_var=bool(lev.pvalue >= alpha))
        ss_between = sum(len(v) * (v.mean() - grand.mean()) ** 2 for v in vals)
        ss_total = ((grand - grand.mean()) ** 2).sum()
        eta = ss_between / ss_total if ss_total else 0.0
        name = "one-way ANOVA" if lev.pvalue >= alpha else "Welch's ANOVA"
        out = result(q, "all group means are equal", "at least one mean differs", name, "independent groups, approximately normal residuals" + ("" if lev.pvalue >= alpha else "; unequal variances, so Welch's version"),
                     r.statistic, r.pvalue, {"name": "eta squared", "value": float(eta), "magnitude": magnitude(eta, (0.01, 0.06, 0.14))}, None, checks, {k: len(v) for k, v in data.items()},
                     {"means": {k: float(v.mean()) for k, v in data.items()}}, alpha=alpha)
        if r.pvalue < alpha:
            tk = stats.tukey_hsd(*vals)
            keys = list(data)
            out["post_hoc"] = {"test": "Tukey HSD", "pairs": [{"a": keys[i], "b": keys[j], "difference": float(vals[i].mean() - vals[j].mean()), "p_value": float(tk.pvalue[i, j])}
                                                             for i in range(len(keys)) for j in range(i + 1, len(keys))]}
        return out
    r = stats.kruskal(*vals)
    eps = (r.statistic - len(vals) + 1) / (n_total - len(vals)) if n_total > len(vals) else 0.0
    return result(q, f"all groups have the same distribution of {measure}", "at least one group differs", "Kruskal-Wallis H test", "independent groups; normality doubtful",
                  r.statistic, r.pvalue, {"name": "epsilon squared", "value": float(max(0.0, eps)), "magnitude": magnitude(max(0.0, eps), (0.01, 0.08, 0.26))}, None, checks,
                  {k: len(v) for k, v in data.items()}, {"medians": {k: float(np.median(v)) for k, v in data.items()}}, alpha=alpha)


def independence(table: list[list[int]], row_labels: list[str], col_labels: list[str], alpha: float = ALPHA) -> dict:
    t = np.asarray(table, dtype=float)
    if t.ndim != 2 or min(t.shape) < 2:
        raise TaskError("insufficient_data", "A contingency table needs at least 2 rows and 2 columns.")
    chi = stats.chi2_contingency(t, correction=True)
    expected = chi.expected_freq
    small = float((expected < 5).mean())
    n = t.sum()
    v = np.sqrt(chi.statistic / (n * (min(t.shape) - 1))) if n else 0.0
    checks = [{"test": "expected_counts", "share_below_5": small, "ok": small <= 0.2, "note": "chi-square approximation needs most expected counts >= 5"}]
    q = "Are the two categorical variables associated?"
    effect = {"name": "Cramer's V", "value": float(v), "magnitude": magnitude(v, (0.1, 0.3, 0.5))}
    if t.shape == (2, 2) and small > 0:
        f = stats.fisher_exact(t)
        return result(q, "the variables are independent", "the variables are associated", "Fisher's exact test", "2x2 table with small expected counts", f.statistic, f.pvalue, effect, None, checks, {"total": int(n)},
                      {"odds_ratio": float(f.statistic), "table": t.tolist(), "rows": row_labels, "columns": col_labels}, alpha=alpha)
    return result(q, "the variables are independent", "the variables are associated", "chi-square test of independence" + (" (Yates-corrected)" if t.shape == (2, 2) else ""),
                  "two categorical variables, counts", chi.statistic, chi.pvalue, effect, None, checks, {"total": int(n)},
                  {"df": int(chi.dof), "table": t.tolist(), "expected": expected.round(3).tolist(), "rows": row_labels, "columns": col_labels}, alpha=alpha)


def correlation_test(x: Any, y: Any, names: tuple[str, str], method: str = "auto", alpha: float = ALPHA) -> dict:
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if len(x) < 4:
        raise TaskError("insufficient_data", "At least 4 complete pairs are needed for a correlation test.")
    checks = [normality(x), normality(y)]
    use_pearson = method == "pearson" or (method == "auto" and _approx_normal(checks))
    q = f"Are {names[0]} and {names[1]} associated?"
    if use_pearson:
        r = stats.pearsonr(x, y)
        ci = r.confidence_interval(1 - alpha)
        res = result(q, "Pearson correlation = 0", "correlation != 0", "Pearson correlation test", "two continuous variables, approximately normal, linear relationship", r.statistic, r.pvalue,
                     {"name": "Pearson r", "value": float(r.statistic), "magnitude": magnitude(abs(r.statistic), (0.1, 0.3, 0.5))},
                     {"parameter": "r", "estimate": float(r.statistic), "level": 1 - alpha, "low": float(ci.low), "high": float(ci.high), "method": "Fisher z"}, checks, {"pairs": len(x)},
                     {"r_squared": float(r.statistic**2)}, alpha=alpha)
    else:
        r = stats.spearmanr(x, y)
        res = result(q, "Spearman rank correlation = 0", "rank correlation != 0", "Spearman rank correlation test", "monotonic association; normality doubtful or ordinal data", r.statistic, r.pvalue,
                     {"name": "Spearman rho", "value": float(r.statistic), "magnitude": magnitude(abs(r.statistic), (0.1, 0.3, 0.5))}, None, checks, {"pairs": len(x)}, alpha=alpha)
    res["causation_note"] = (f"Correlation between {names[0]} and {names[1]} does not show that one causes the other. Confounding variables, reverse causation, selection effects "
                             "or chance can produce it. Establishing causation needs a randomised experiment or an explicit causal design (see experiment_designer).")
    return res


def one_sample(x: Any, mu: float, measure: str = "value", alpha: float = ALPHA) -> dict:
    x = _clean(x)
    if len(x) < 2:
        raise TaskError("insufficient_data", "At least 2 observations are needed.")
    check = normality(x)
    q = f"Does mean {measure} differ from {mu}?"
    if _approx_normal([check]):
        r = stats.ttest_1samp(x, mu)
        ci = r.confidence_interval(1 - alpha)
        d = (x.mean() - mu) / x.std(ddof=1) if x.std(ddof=1) > 0 else 0.0
        return result(q, f"mean = {mu}", f"mean != {mu}", "one-sample t-test", "approximately normal or n >= 30", r.statistic, r.pvalue,
                      {"name": "Cohen's d", "value": float(d), "magnitude": magnitude(abs(d), (0.2, 0.5, 0.8))}, {"parameter": "mean", "estimate": float(x.mean()), "level": 1 - alpha, "low": float(ci.low), "high": float(ci.high)},
                      [check], {"n": len(x)}, alpha=alpha)
    r = stats.wilcoxon(x - mu)
    return result(q, f"median = {mu}", f"median != {mu}", "Wilcoxon signed-rank test (one sample)", "normality doubtful", r.statistic, r.pvalue, None, {"parameter": "median", "estimate": float(np.median(x))}, [check], {"n": len(x)}, alpha=alpha)


def proportion_test(k: int, n: int, p0: float, alpha: float = ALPHA) -> dict:
    if not 0 <= k <= n or n == 0:
        raise TaskError("invalid_inputs", "Need 0 <= successes <= trials and trials > 0.")
    r = stats.binomtest(k, n, p0)
    h = 2 * np.arcsin(np.sqrt(k / n)) - 2 * np.arcsin(np.sqrt(p0))
    return result(f"Does the proportion differ from {p0}?", f"p = {p0}", f"p != {p0}", "exact binomial test", "count of successes in independent trials", k / n, r.pvalue,
                  {"name": "Cohen's h", "value": float(h), "magnitude": magnitude(abs(h), (0.2, 0.5, 0.8))},
                  {"parameter": "proportion", "estimate": k / n, "level": 1 - alpha, "low": wilson(k, n, 1 - alpha)[0], "high": wilson(k, n, 1 - alpha)[1], "method": "Wilson score"}, [], {"trials": n}, alpha=alpha)


# --------------------------------------------------------------------------- selection


def select_test(goal: str, outcome_type: str, groups: int = 0, paired: bool = False, n_per_group: int | None = None) -> dict:
    """Rule-based recommendation mirroring standard decision trees (documented, deterministic)."""
    small = n_per_group is not None and n_per_group < 30
    if goal == "association":
        if outcome_type == "categorical":
            return {"test": "chi-square test of independence (Fisher's exact for sparse 2x2)", "operation": "independence", "effect_size": "Cramer's V",
                    "assumptions": ["independent observations", "expected counts mostly >= 5"]}
        return {"test": "Pearson correlation (Spearman if non-normal, ordinal or non-linear monotonic)", "operation": "correlation", "effect_size": "r / rho",
                "assumptions": ["independent pairs", "linearity for Pearson", "approximate normality for Pearson inference"]}
    if goal == "difference":
        if outcome_type == "categorical":
            return {"test": "chi-square / Fisher's exact test on the group x outcome table", "operation": "independence", "effect_size": "Cramer's V / odds ratio", "assumptions": ["independent observations"]}
        if groups == 1:
            return {"test": "one-sample t-test (Wilcoxon signed-rank if non-normal and small)", "operation": "one_sample", "effect_size": "Cohen's d", "assumptions": ["independent observations"]}
        if groups == 2:
            if paired:
                return {"test": "paired t-test (Wilcoxon signed-rank if differences non-normal" + (" — likely at this sample size" if small else "") + ")", "operation": "compare_two", "paired": True,
                        "effect_size": "Cohen's dz / rank-biserial", "assumptions": ["pairs are matched", "differences approximately normal for the t-test"]}
            return {"test": "Welch's t-test (Mann-Whitney U if non-normal" + (" — check normality carefully at this sample size" if small else "") + ")", "operation": "compare_two", "paired": False,
                    "effect_size": "Hedges' g / rank-biserial", "assumptions": ["independent groups", "approximate normality or n >= 30 per group"]}
        return {"test": "one-way ANOVA / Welch's ANOVA (Kruskal-Wallis if non-normal), then Tukey HSD", "operation": "compare_many", "effect_size": "eta squared / epsilon squared",
                "assumptions": ["independent groups", "approximately normal residuals", "check equal variances (Levene)"]}
    if goal == "prediction":
        return {"test": "ordinary least squares regression (logistic regression for a binary outcome)", "operation": "regression", "effect_size": "R-squared / coefficients with CIs",
                "assumptions": ["linearity", "independent errors", "constant error variance", "no extreme multicollinearity"]}
    raise TaskError("invalid_inputs", "goal must be association, difference or prediction.")


# --------------------------------------------------------------------------- corrections, bootstrap, power


def adjust_pvalues(pvalues: list[float], method: str = "holm", alpha: float = ALPHA) -> dict:
    p = np.asarray(pvalues, dtype=float)
    if np.any((p < 0) | (p > 1)) or not len(p):
        raise TaskError("invalid_inputs", "p-values must lie in [0, 1].")
    m = len(p)
    if method == "bonferroni":
        adj = np.minimum(1, p * m)
    elif method == "holm":
        order = np.argsort(p)
        adj_sorted = np.maximum.accumulate(np.minimum(1, (m - np.arange(m)) * p[order]))
        adj = np.empty(m)
        adj[order] = adj_sorted
    elif method in {"bh", "fdr_bh", "benjamini_hochberg"}:
        adj = stats.false_discovery_control(p, method="bh")
        method = "benjamini_hochberg"
    else:
        raise TaskError("invalid_inputs", "method must be bonferroni, holm or benjamini_hochberg.")
    return {"method": method, "controls": "false discovery rate" if method == "benjamini_hochberg" else "family-wise error rate", "alpha": alpha,
            "raw": p.tolist(), "adjusted": [float(v) for v in adj], "reject": [bool(v < alpha) for v in adj], "tests": m}


def bootstrap_ci(x: Any, statistic: str = "mean", level: float = 0.95, resamples: int = 2000, seed: int = 0, y: Any = None) -> dict:
    x = _clean(x)
    if len(x) < 5:
        raise TaskError("insufficient_data", "Bootstrap needs at least 5 observations.")
    funcs = {"mean": np.mean, "median": np.median, "std": lambda a, axis=-1: np.std(a, ddof=1, axis=axis)}
    if statistic == "mean_difference":
        yv = _clean(y)
        if len(yv) < 5:
            raise TaskError("insufficient_data", "Second sample needs at least 5 observations.")
        data, fn = (x, yv), (lambda a, b, axis=-1: np.mean(a, axis=axis) - np.mean(b, axis=axis))
        estimate = float(x.mean() - yv.mean())
    elif statistic in funcs:
        data, fn = (x,), (lambda a, axis=-1, f=funcs[statistic]: f(a, axis=axis))
        estimate = float(fn(x))
    else:
        raise TaskError("invalid_inputs", "statistic must be mean, median, std or mean_difference.")
    res = stats.bootstrap(data, fn, confidence_level=level, n_resamples=min(resamples, 10000), method="BCa", random_state=np.random.default_rng(seed), vectorized=True)
    return {"statistic": statistic, "estimate": estimate, "level": level, "low": float(res.confidence_interval.low), "high": float(res.confidence_interval.high), "method": "BCa bootstrap",
            "resamples": min(resamples, 10000), "seed": seed, "standard_error": float(res.standard_error)}


def power_two_sample(effect_size: float | None = None, n_per_group: float | None = None, power: float | None = None, alpha: float = ALPHA) -> dict:
    """Two-sided two-sample t-test power via the noncentral t distribution. Solve for the missing one."""
    def pw(d: float, n: float) -> float:
        df = 2 * n - 2
        nc = d * np.sqrt(n / 2)
        tcrit = stats.t.ppf(1 - alpha / 2, df)
        return float(1 - stats.nct.cdf(tcrit, df, nc) + stats.nct.cdf(-tcrit, df, nc))

    given = sum(v is not None for v in (effect_size, n_per_group, power))
    if given != 2:
        raise TaskError("invalid_inputs", "Supply exactly two of effect_size, n_per_group and power.")
    if power is None:
        value = pw(abs(effect_size), n_per_group)
        solved = {"power": value}
    elif n_per_group is None:
        if not 0 < power < 1 or not effect_size:
            raise TaskError("invalid_inputs", "power must be in (0,1) and effect_size non-zero.")
        lo, hi = 2.0, 2.0
        while pw(abs(effect_size), hi) < power:
            hi *= 2
            if hi > 1e7:
                raise TaskError("invalid_inputs", "Effect too small to reach that power with a feasible sample.")
        for _ in range(100):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if pw(abs(effect_size), mid) < power else (lo, mid)
        n_req = int(np.ceil(hi))
        solved = {"n_per_group": n_req, "total_n": 2 * n_req, "achieved_power": pw(abs(effect_size), n_req)}
    else:
        lo, hi = 1e-4, 10.0
        for _ in range(100):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if pw(mid, n_per_group) < power else (lo, mid)
        solved = {"minimum_detectable_effect": float(hi)}
    return {"test": "two-sided two-sample t-test", "alpha": alpha, "effect_size_metric": "Cohen's d", "inputs": {"effect_size": effect_size, "n_per_group": n_per_group, "power": power}, **solved,
            "method": "noncentral t distribution (scipy.stats.nct), bisection for inverse problems"}


def power_two_proportions(p1: float, p2: float, power: float = 0.8, alpha: float = ALPHA) -> dict:
    """Sample size per group for comparing two proportions (normal approximation, Cohen's h)."""
    if not (0 < p1 < 1 and 0 < p2 < 1) or p1 == p2:
        raise TaskError("invalid_inputs", "Proportions must lie strictly between 0 and 1 and differ.")
    h = abs(2 * np.arcsin(np.sqrt(p1)) - 2 * np.arcsin(np.sqrt(p2)))
    # 2*asin(sqrt(p_hat)) has variance 1/n; the difference of two independent groups has variance 2/n.
    n = 2 * ((stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)) / h) ** 2
    return {"test": "two-sided two-proportion z-test", "p1": p1, "p2": p2, "cohen_h": float(h), "alpha": alpha, "power": power, "n_per_group": int(np.ceil(n)), "total_n": 2 * int(np.ceil(n)),
            "method": "normal approximation with arcsine (Cohen's h) transformation"}
