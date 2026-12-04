# Decision methods

All arithmetic uses Python `fractions.Fraction` (exact rationals). Values are rounded half-up for display only (6 decimals unless stated). Inputs accept JSON numbers or numeric strings; booleans, NaN and magnitudes above 10^18 are rejected. Every tool validates its input against a JSON schema before running and returns a structured error code on failure: `missing_inputs`, `invalid_inputs`, `invalid_probability`, `invalid_denominator`, `unit_mismatch`, `cycle`.

NEXUS never invents scores, weights, probabilities or durations. Missing values are reported, not filled.

## Weighted decision matrix
- Normalisation per criterion to [0, 1]: with a declared scale `(x − min)/(max − min)` (benefit) or `(max − x)/(max − min)` (cost); without a scale, min–max across the options. Equal scores give 1 for all (the criterion cannot change the ranking). Scores outside a declared scale are rejected.
- Weights: non-negative, normalised `w_i / Σw`; sum zero → `invalid_denominator`.
- Score `S_a = Σ w_i n_ai`. Ranking ties are reported, never broken silently.
- Hard constraints are applied **before** recommending: the recommendation is the best feasible option; if a higher-scoring option is infeasible, the report says so.
- `weights_basis: illustrative` → calculations marked `hypothetical`, result labelled "Provisional"; subjective scores without a rubric are flagged.
- Caveat stated in output: min–max normalisation can reverse ranks when options are added or removed.

## Weight sensitivity (exact breakpoints)
Move one weight `w_k = t ∈ [0,1]` and rescale the others `w_j(1−t)/(1−w_k)`. Each option's score is linear in t, so for leader L and rival b: `D(t) = B + t(A − B)` with `A = n_Lk − n_bk`, `B = (R_L − R_b)/(1 − w_k)`, `R` = the leader-independent remainder. Breakpoint `t* = B/(B − A)` when in [0,1]. The nearest breakpoints on each side bound the stable interval; the winner beyond is found by evaluating just past it. A breakpoint within 10 percentage points of the current weight marks the result **fragile** (documented threshold).

Worked check (tests): the example matrix's quality weight 0.6 has breakpoint 5/8 = 62.5% (Hybrid overtakes), cost 5/29 ≈ 17.24%, privacy 3/19 ≈ 15.79%.

## Constraint filter
Operators `<= < >= > == != in`. Attribute values may carry units; a unit differing from the constraint's is an error. For each target, hard numeric constraints are intersected into an interval; an empty interval is reported as contradictory constraints. Missing data → "unverified", not "feasible".

## Pairwise comparison (AHP, geometric-mean method)
Saaty 1/9..9 reciprocal matrix; every pair exactly once. Weights = normalised row geometric means. `λmax = mean((A·w)_i / w_i)`, `CI = (λmax − n)/(n − 1)`, `CR = CI/RI_n` with Saaty's random indices (3: 0.58 … 10: 1.49). CR > 0.10 → inconsistent judgements (check fails). Uses floating point for the nth roots.

## Pareto dominance
a dominates b iff a is at least as good on every criterion (direction-adjusted raw values) and strictly better on one. Weights are not used.

## Scenarios, regret, expected value
- Outcome table supplied, or computed from restricted expressions per alternative with variable values per scenario.
- Maximin: best worst case (min for maximise, max for minimise). Savage regret: `|best_s − x_as|`; choose the smallest maximum regret.
- Expected value only when **every** scenario has a probability **and** a `probability_basis` is stated; each probability in [0,1], sum within 1e−9 of 1. Estimated or illustrative probabilities mark the result hypothetical.
- If the rules agree, the choice is reported as robust across the supplied scenarios; otherwise the dependence on risk attitude is stated. Scenarios are described as conditions to test against, not forecasts.

## Decision trees
Backward induction: terminal value; chance node `Σ p (child − cost)`; decision node best of `(child − cost)` (cost added when minimising). Validates unique IDs, references, cycles (error `cycle`), depth ≤ 12, chance probabilities summing to 1, no probabilities on decision branches.

## Cost-benefit
Monthly cash-flow schedule over the horizon from `one_time`, `monthly` and `yearly` lines (start/end months). Totals, net benefit, benefit-cost ratio (undefined when costs are zero — reported, not divided), first month of non-negative cumulative net (payback), optional NPV `Σ net_m / (1 + r/12)^m` (nominal annual rate, monthly compounding). One currency per analysis; mixed currencies → `unit_mismatch`.

## One-variable and multi-variable sensitivity
- One variable: evaluate every alternative on an even grid (default 21 points) from low to high; where the leader changes, the root is solved exactly if the difference is linear in the variable (checked at the midpoint), otherwise by 60-step bisection (reported with "≈").
- Tornado: swing of the base leader's outcome when each ranged variable moves low→high with others at base; variables that flip the choice are listed.
- Corners: all 2^n low/high combinations for n ≤ 8; counts how often the base choice still wins, and the best and adverse outcomes.

## Expressions (no code execution)
`numeric.Expression` parses with `ast` and accepts only numbers, declared variable names, `+ − * /`, integer powers up to 10, and `min/max/abs`. Attribute access, other calls, comprehensions, lambdas and undefined names are rejected; division by zero → `invalid_denominator`. Length ≤ 500, nesting ≤ 40.

## Risk register
Ordinal priority from a likelihood (rare … almost certain) × impact (low … critical) lookup table; unknown likelihood with critical impact → high. Expected loss `p × impact_cost` only with a probability basis; total assumes independent, additive risks (stated). The output states the known weakness of risk matrices (Cox 2008).

## Resource allocation
Exhaustive search over all subsets of ≤ 16 options (≤ 65,536) subject to budget, hours, `requires` and `excludes`; maximise stated benefit, ties broken by lower cost. Total cost = direct + recurring × horizon months. Opportunity cost = benefit of the best excluded option. An option costing at least as much as another for no more benefit is reported as dominated (complementary options linked by `requires` are exempt).

## Reversibility
Irreversible if any irreversible consequence is declared; costly to reverse if any of cost/time/lock-in is high, data migration is complex or rollback is unavailable; partially reversible on moderate factors; otherwise reversible. Classes resting on undeclared factors get the suffix `_unconfirmed`. Hard-to-reverse + non-low uncertainty → pilot first.

## Roadmap duration
Kahn topological phases. CPM forward pass (earliest start), backward pass (latest finish); critical path = zero slack. Duration = max(critical path assuming parallel work, total effort hours / weekly capacity) so one shared capacity is not double-counted. No estimates → no schedule.

## Qualitative methods
First principles, logic, assumptions, consequences, decomposition, pre-/post-mortem, devil's advocate and review use rule tables and lexical signals. Their findings are labelled `[Hypothesis]` or "potential" where they come from patterns rather than from supplied evidence. Method notes and sources: `nexus/knowledge/notes.json`.
