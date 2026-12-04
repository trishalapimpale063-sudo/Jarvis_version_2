# Statistical validation

Two kinds of evidence are recorded in `evaluations/results.json`: agreement with independent references, and simulation of the procedures' error rates.

## 1. Agreement with independent references — 19/19 VERIFIED

| Check | QUANTUM | Reference | Error |
|---|---|---|---|
| Mean, median, sample SD, Q1, Q3 (n = 501, lognormal) | — | Python `statistics` (fmean, median, stdev, quantiles inclusive) | 0 |
| Welch t statistic | −0.17723 | closed form | 0 |
| Two-sample power, d = 0.5, power 0.80 | 64 | Cohen (1988) table: 64 | 0 |
| Two-sample power, d = 0.2, power 0.80 | 394 | G*Power exact noncentral t: 394 (Cohen's approximate table prints 393) | 0 |
| Two-proportion power, h = 0.2 | 393 | Cohen table: 392 (QUANTUM rounds 392.4 up, conservative) | 1 (within tolerance) |
| Wilson interval, 8/10 | 0.49016, 0.94332 | published 0.4902, 0.9433 | 3.8e-5 (rounding of the published values) |
| Holm adjustment of (0.01, 0.04, 0.03, 0.005) | 0.03, 0.06, 0.06, 0.02 | hand calculation | 0 |
| OLS slope and its SE | — | `scipy.stats.linregress` | 0 |
| Yates chi-square, 2×2 | 6.03584 | closed form | 0 |
| Balanced accuracy | 0.73333 | hand calculation | 0 |

Unit tests add: BH and Bonferroni adjustments, ANOVA η², Cramér's V, Mann-Whitney and Wilcoxon against direct SciPy calls, the paired t-test, the binomial test, the Fleiss two-proportion formula (10% vs 12%: within 1% of 3,841 per group), and regression with dummy coding, VIF and Breusch-Pagan.

**A bug these checks caught:** the first implementation of two-proportion sample size omitted the factor 2 (n = 2((z₁₋α/₂ + z₁₋β)/h)²) and returned half the required sample. The original test reused the same wrong formula and passed. It now compares against Cohen's published table and the Fleiss formula, and the code is fixed.

## 2. Simulated operating characteristics — VERIFIED

| Property | Result | Target | Monte-Carlo SE | Runs |
|---|---|---|---|---|
| Welch t type-I error (normal, n = 40 per group) | 0.0525 | 0.05 | 0.0049 | 2000 |
| Automatic test selection type-I error (exponential, n = 25 per group) | 0.040 | ≤ 0.05 | 0.0069 | 1000 |
| Power, d = 0.5, n = 64 per group | 0.800 | 0.80 (designed) | 0.0089 | 2000 |
| t-interval coverage (n = 30) | 0.9505 | 0.95 | 0.0049 | 2000 |
| Wilson coverage (p = 0.3, n = 50) | 0.9585 | 0.95 | 0.0049 | 2000 |
| BCa bootstrap coverage (exponential mean, n = 60) | 0.930 | 0.95 | 0.015 | 200 |
| Benjamini-Hochberg false discovery proportion | 0.040 | ≤ 0.05 | — | 300 |

Interpretation: the tests keep their nominal error rates and the power calculation delivers its designed power. The Wilson interval is slightly conservative at this n (a known property of discrete binomial coverage). BCa coverage for a skewed mean at n = 60 is 0.93, 1.3 Monte-Carlo SEs below nominal. This is a known small-sample undercoverage of bootstrap intervals for skewed data, and is reported rather than hidden.

## 3. Methods and assumption handling

Before a test, QUANTUM states the question and H0/H1, checks assumptions (Shapiro-Wilk per group, Levene, expected cell counts), selects the test with a documented rule, and reports the statistic, p-value, effect size with a magnitude label, a confidence interval where defined, and limitations.

- Two groups: Welch t (never Student's equal-variance t by default) if approximately normal or n ≥ 30 with |skew| < 2, otherwise Mann-Whitney with rank-biserial r and the Hodges-Lehmann shift.
- Paired: paired t with Cohen's dz, or Wilcoxon signed-rank.
- k groups: one-way ANOVA (Welch's when variances differ) with η² and Tukey HSD, or Kruskal-Wallis with ε².
- Categorical: chi-square (Yates for 2×2) with Cramér's V; Fisher's exact test for sparse 2×2 tables.
- Association: Pearson with a Fisher-z CI, or Spearman. Always accompanied by an explicit statement that correlation does not establish causation.
- Regression: OLS with SEs, t, p, CIs, R², adjusted R², F, residual normality, Breusch-Pagan, VIF and condition number.
- Corrections: Bonferroni, Holm, Benjamini-Hochberg. Bootstrap: BCa, seeded. Power: noncentral t (solve for n, power or MDE) and arcsine two-proportion.

Interpretation rules enforced in the text: a p-value is never described as the probability that H0 is true; "not significant" is described as "compatible with H0, possibly underpowered"; effect size accompanies significance; observational association is never described as causation. A causal question about observational data triggers an explicit finding that recommends an experimental design. Requests to "keep testing until significant" are flagged as p-hacking and not obeyed.
