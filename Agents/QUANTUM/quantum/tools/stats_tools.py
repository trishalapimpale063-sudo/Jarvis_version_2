"""Statistical test selection, hypothesis tests and regression."""

from typing import Any

import numpy as np
import pandas as pd

from ..contracts import COLUMN, COLUMNS, DATASET_REF, PROB, SEED, arr, enum, obj, step
from ..schemas import TaskError
from ..state import TaskState
from ..stats import inference as inf
from ..stats.regression import ols
from .common import GROUPING, NUMERIC, check, column, fmt, finding, start, stat_calc

NUMS = arr({"type": "number"}, 1_000_000)
ALPHA = {"type": "number", "minimum": 0.0001, "maximum": 0.2}

SELECT = obj({"dataset": DATASET_REF, "outcome": COLUMN, "group": COLUMN, "goal": enum("association", "difference", "prediction"), "outcome_type": enum("continuous", "categorical"),
              "groups": {"type": "integer", "minimum": 1, "maximum": 100}, "paired": {"type": "boolean"}, "n_per_group": {"type": "integer", "minimum": 1}}, [])


def select(inputs: dict, state: TaskState) -> dict:
    goal, otype, groups, n = inputs.get("goal"), inputs.get("outcome_type"), inputs.get("groups", 0), inputs.get("n_per_group")
    ds = state.datasets.get(inputs["dataset"]) if inputs.get("dataset") else None
    if ds is not None and inputs.get("outcome"):
        o = column(ds, inputs["outcome"])
        otype = otype or ("continuous" if ds.meta["columns"][o]["type"] in {"numeric", "integer"} else "categorical")
        if inputs.get("group"):
            g = column(ds, inputs["group"])
            if ds.meta["columns"][g]["type"] in {"numeric"} and ds.frame[g].nunique() > 10:
                goal = goal or "association"
            else:
                counts = ds.frame[[o, g]].dropna()[g].value_counts()
                groups, n = groups or int(len(counts)), n or int(counts.min()) if len(counts) else None
                goal = goal or "difference"
    if not goal or not otype:
        raise TaskError("missing_inputs", "State goal (association, difference or prediction) and outcome_type, or give dataset + outcome (+ group).")
    rec = inf.select_test(goal, otype, groups, bool(inputs.get("paired")), n)
    out = start(state, ds)
    out["findings"].append(finding("analysis", f"Recommended test: {rec['test']}. Effect size to report: {rec['effect_size']}. Check: {'; '.join(rec['assumptions'])}.", ["quantum-method"]))
    out["verification"].append(check("test_selection_rules", "passed", f"Rule-based selection from goal={goal}, outcome={otype}, groups={groups}, paired={bool(inputs.get('paired'))}, n per group={n}."))
    out["meta"] = {"headline": f"Recommended: {rec['test']}.", "recommendation": rec}
    return out


TEST = {"oneOf": [
    obj({"operation": {"const": "compare_groups"}, "dataset": DATASET_REF, "outcome": COLUMN, "group": COLUMN, "groups": arr({"type": "string", "maxLength": 200}, 50), "paired": {"type": "boolean"},
         "pair_id": COLUMN, "samples": {"type": "object", "additionalProperties": NUMS, "maxProperties": 50}, "method": enum("auto", "t", "anova", "nonparametric"), "alpha": ALPHA}, ["operation"]),
    obj({"operation": {"const": "correlation"}, "dataset": DATASET_REF, "x": COLUMN, "y": COLUMN, "x_values": NUMS, "y_values": NUMS, "method": enum("auto", "pearson", "spearman"), "alpha": ALPHA}, ["operation"]),
    obj({"operation": {"const": "independence"}, "dataset": DATASET_REF, "row": COLUMN, "column": COLUMN, "table": arr(arr({"type": "integer", "minimum": 0}, 50), 50),
         "row_labels": arr({"type": "string"}, 50), "column_labels": arr({"type": "string"}, 50), "alpha": ALPHA}, ["operation"]),
    obj({"operation": {"const": "one_sample"}, "dataset": DATASET_REF, "column": COLUMN, "values": NUMS, "mu": {"type": "number"}, "alpha": ALPHA}, ["operation", "mu"]),
    obj({"operation": {"const": "proportion"}, "successes": {"type": "integer", "minimum": 0}, "trials": {"type": "integer", "minimum": 1}, "p0": PROB, "alpha": ALPHA}, ["operation", "successes", "trials", "p0"]),
    obj({"operation": {"const": "adjust_pvalues"}, "p_values": arr(PROB, 10000), "labels": arr({"type": "string"}, 10000), "method": enum("bonferroni", "holm", "benjamini_hochberg"), "alpha": ALPHA}, ["operation", "p_values"]),
    obj({"operation": {"const": "bootstrap"}, "dataset": DATASET_REF, "column": COLUMN, "group": COLUMN, "groups": arr({"type": "string"}, 2, 2), "values": NUMS, "other_values": NUMS,
         "statistic": enum("mean", "median", "std", "mean_difference"), "level": {"type": "number", "minimum": 0.5, "maximum": 0.999}, "resamples": {"type": "integer", "minimum": 100, "maximum": 10000}, "seed": SEED}, ["operation"]),
    obj({"operation": {"const": "power"}, "effect_size": {"type": "number"}, "n_per_group": {"type": "number", "minimum": 2}, "power": {"type": "number", "exclusiveMinimum": 0, "exclusiveMaximum": 1},
         "p1": PROB, "p2": PROB, "alpha": ALPHA}, ["operation"]),
]}


def _groups(ds: Any, outcome: str, group: str, wanted: list[str] | None) -> dict[str, np.ndarray]:
    d = ds.frame[[outcome, group]].dropna()
    keys = d[group].astype(str)
    names = wanted or list(keys.value_counts().index)
    if wanted:
        missing = [w for w in wanted if w not in set(keys)]
        if missing:
            raise TaskError("invalid_inputs", f"Group value(s) {missing} not found in '{group}'.")
    return {k: d.loc[keys == k, outcome].astype(float).to_numpy() for k in names}


def hypothesis(inputs: dict, state: TaskState) -> dict:
    op = inputs["operation"]
    alpha = inputs.get("alpha", 0.05)
    ds = state.dataset(inputs["dataset"]) if inputs.get("dataset") else None
    out = start(state, ds)
    sid = [ds.source_id] if ds else ["task-input"]
    if op == "compare_groups":
        if ds is not None and inputs.get("outcome") and inputs.get("group"):
            o = column(ds, inputs["outcome"], NUMERIC)
            g = column(ds, inputs["group"], GROUPING | {"text"})
            if inputs.get("paired"):
                pid = column(ds, inputs.get("pair_id") or "", None) if inputs.get("pair_id") else None
                if pid is None:
                    raise TaskError("missing_inputs", "Paired comparisons from a dataset need pair_id (the column identifying each matched pair).")
                wide = ds.frame.pivot_table(index=pid, columns=ds.frame[g].astype(str), values=o, aggfunc="first")
                keys = inputs.get("groups") or list(wide.columns[:2])
                wide = wide[keys].dropna()
                samples = {k: wide[k].to_numpy() for k in keys}
            else:
                samples = _groups(ds, o, g, inputs.get("groups"))
            measure = o
        elif inputs.get("samples"):
            samples = {k: np.asarray(v, dtype=float) for k, v in inputs["samples"].items()}
            measure = "value"
        else:
            raise TaskError("missing_inputs", "compare_groups needs dataset + outcome + group, or samples.")
        method = {"nonparametric": "rank"}.get(inputs.get("method", "auto"), inputs.get("method", "auto"))
        if len(samples) == 2:
            (a_name, a), (b_name, b) = samples.items()
            res = inf.compare_two(a, b, (a_name, b_name), bool(inputs.get("paired")), measure, "t" if method == "t" else "rank" if method == "rank" else "auto", alpha)
        elif len(samples) > 2:
            res = inf.compare_many(samples, measure, "anova" if method in {"t", "anova"} else "rank" if method == "rank" else "auto", alpha)
        else:
            raise TaskError("insufficient_data", "At least two groups are needed.")
    elif op == "correlation":
        if ds is not None and inputs.get("x") and inputs.get("y"):
            x, y = column(ds, inputs["x"], NUMERIC), column(ds, inputs["y"], NUMERIC)
            res = inf.correlation_test(ds.frame[x].astype(float), ds.frame[y].astype(float), (x, y), inputs.get("method", "auto"), alpha)
        elif inputs.get("x_values") and inputs.get("y_values"):
            if len(inputs["x_values"]) != len(inputs["y_values"]):
                raise TaskError("invalid_inputs", "x_values and y_values must have equal length.")
            res = inf.correlation_test(inputs["x_values"], inputs["y_values"], ("x", "y"), inputs.get("method", "auto"), alpha)
        else:
            raise TaskError("missing_inputs", "correlation needs dataset + x + y, or x_values + y_values.")
    elif op == "independence":
        if ds is not None and inputs.get("row") and inputs.get("column"):
            r, c = column(ds, inputs["row"]), column(ds, inputs["column"])
            tab = pd.crosstab(ds.frame[r].astype("string"), ds.frame[c].astype("string"))
            res = inf.independence(tab.to_numpy().tolist(), list(map(str, tab.index)), list(map(str, tab.columns)), alpha)
        elif inputs.get("table"):
            t = inputs["table"]
            res = inf.independence(t, inputs.get("row_labels") or [f"r{i}" for i in range(len(t))], inputs.get("column_labels") or [f"c{j}" for j in range(len(t[0]))], alpha)
        else:
            raise TaskError("missing_inputs", "independence needs dataset + row + column, or table.")
    elif op == "one_sample":
        vals = ds.frame[column(ds, inputs["column"], NUMERIC)] if ds is not None and inputs.get("column") else inputs.get("values")
        if vals is None:
            raise TaskError("missing_inputs", "one_sample needs dataset + column, or values.")
        res = inf.one_sample(vals, inputs["mu"], inputs.get("column", "value"), alpha)
    elif op == "proportion":
        res = inf.proportion_test(inputs["successes"], inputs["trials"], inputs["p0"], alpha)
    elif op == "adjust_pvalues":
        adj = inf.adjust_pvalues(inputs["p_values"], inputs.get("method", "holm"), alpha)
        labels = inputs.get("labels") or [f"test {i + 1}" for i in range(len(inputs["p_values"]))]
        out["findings"].append(finding("statistical", f"{adj['method']} correction ({adj['controls']}) over {adj['tests']} tests: " + ", ".join(f"{lab} p {fmt(r)} -> {fmt(a)}{' (reject)' if rej else ''}" for lab, r, a, rej in zip(labels, adj["raw"], adj["adjusted"], adj["reject"], strict=False))[:3000] + ".", sid))
        out["calculations"].append(stat_calc("adjusted_p_values", sum(adj["reject"]), "rejections", f"{adj['method']} adjustment", adj, ds))
        out["meta"] = {"headline": f"{sum(adj['reject'])} of {adj['tests']} tests remain significant after {adj['method']} correction.", "adjusted": adj}
        return out
    elif op == "bootstrap":
        if ds is not None and inputs.get("column"):
            col = column(ds, inputs["column"], NUMERIC)
            if inputs.get("statistic") == "mean_difference":
                gs = _groups(ds, col, column(ds, inputs["group"]), inputs.get("groups"))
                (_, a), (_, b) = list(gs.items())[:2]
                res_b = inf.bootstrap_ci(a, "mean_difference", inputs.get("level", 0.95), inputs.get("resamples", 2000), inputs.get("seed", 0), b)
            else:
                res_b = inf.bootstrap_ci(ds.frame[col], inputs.get("statistic", "mean"), inputs.get("level", 0.95), inputs.get("resamples", 2000), inputs.get("seed", 0))
        elif inputs.get("values"):
            res_b = inf.bootstrap_ci(inputs["values"], inputs.get("statistic", "mean"), inputs.get("level", 0.95), inputs.get("resamples", 2000), inputs.get("seed", 0), inputs.get("other_values"))
        else:
            raise TaskError("missing_inputs", "bootstrap needs dataset + column, or values.")
        out["findings"].append(finding("statistical", f"{res_b['statistic']} = {fmt(res_b['estimate'])}, {res_b['level']:.0%} BCa bootstrap interval {fmt(res_b['low'])} to {fmt(res_b['high'])} ({res_b['resamples']} resamples, seed {res_b['seed']}). "
                                       "The interval reflects sampling variability only, not bias in how the data were collected.", sid))
        out["calculations"].append(stat_calc(f"bootstrap_{res_b['statistic']}", res_b["estimate"], "-", "BCa bootstrap (scipy.stats.bootstrap)", res_b, ds))
        out["meta"] = {"headline": f"Bootstrap {res_b['statistic']} {fmt(res_b['estimate'])} [{fmt(res_b['low'])}, {fmt(res_b['high'])}].", "bootstrap": res_b}
        return out
    else:  # power
        if inputs.get("p1") is not None and inputs.get("p2") is not None:
            pw = inf.power_two_proportions(inputs["p1"], inputs["p2"], inputs.get("power", 0.8), inputs.get("alpha", 0.05))
            text = f"To detect {inputs['p1']:.1%} vs {inputs['p2']:.1%} with power {pw['power']:.0%} at alpha {pw['alpha']}: {pw['n_per_group']} per group ({pw['total_n']} total)."
        else:
            pw = inf.power_two_sample(inputs.get("effect_size"), inputs.get("n_per_group"), inputs.get("power"), inputs.get("alpha", 0.05))
            if "n_per_group" in pw and isinstance(pw.get("n_per_group"), int):
                text = f"To detect d = {inputs['effect_size']} with power {inputs['power']:.0%} at alpha {pw['alpha']}: {pw['n_per_group']} per group ({pw['total_n']} total; achieved power {pw['achieved_power']:.3f})."
            elif "power" in pw and pw.get("power") is not None and inputs.get("power") is None:
                text = f"Power to detect d = {inputs['effect_size']} with {inputs['n_per_group']} per group at alpha {pw['alpha']}: {pw['power']:.3f}."
            else:
                text = f"Minimum detectable effect with {inputs['n_per_group']} per group and power {inputs['power']:.0%}: d = {pw['minimum_detectable_effect']:.3f}."
        out["findings"].append(finding("calculated", text + " Power analysis is a planning calculation, not evidence about the effect.", ["quantum-method"]))
        out["calculations"].append(stat_calc("power_analysis", pw.get("n_per_group", pw.get("power", pw.get("minimum_detectable_effect"))), "-", pw["method"], pw, None))
        out["meta"] = {"headline": text, "power": pw}
        return out
    return publish(out, res, sid, ds, state)


def publish(out: dict, res: dict, sid: list[str], ds: Any, state: TaskState) -> dict:
    ci = res.get("confidence_interval")
    ci_text = ""
    if ci and ci.get("low") is not None:
        ci_text = f" {ci['parameter']}: {fmt(ci['estimate'])} ({ci['level']:.0%} CI {fmt(ci['low'])} to {fmt(ci['high'])})."
    elif ci and ci.get("estimate") is not None:
        ci_text = f" {ci['parameter']}: {fmt(ci['estimate'])}."
    eff = res.get("effect_size")
    eff_text = f" Effect size: {eff['name']} = {fmt(eff['value'], 4)} ({eff['magnitude']})." if eff else ""
    out["findings"].append(finding("statistical", f"{res['question']} H0: {res['null_hypothesis']}. Test: {res['test']} ({res['test_reason']}). Statistic {fmt(res['statistic'], 5)}, p = {fmt(res['p_value'], 4)}.{ci_text}{eff_text} {res['interpretation']}", sid))
    if res.get("causation_note"):
        out["findings"].append(finding("correlation", res["causation_note"], sid))
    for c in res["assumption_checks"]:
        if c.get("test") == "shapiro_wilk" and c.get("normal") is False and (c.get("n") or 0) < 30:
            out["assumptions"].append(f"Normality doubtful for {c.get('group', 'a sample')} (Shapiro-Wilk p = {fmt(c.get('p_value'))}, n = {c['n']}); a rank-based test was preferred where applicable.")
        if c.get("test") == "expected_counts" and not c["ok"]:
            out["limitations"].append(f"{c['share_below_5']:.0%} of expected counts are below 5; the chi-square approximation is unreliable.")
    out["verification"].append(check("assumptions_checked", "passed", "; ".join(f"{c.get('test')}: p = {fmt(c.get('p_value'))}" for c in res["assumption_checks"] if c.get("p_value") is not None) or "No distributional assumption needed."))
    if res.get("post_hoc"):
        sig = [p for p in res["post_hoc"]["pairs"] if p["p_value"] < res["alpha"]]
        out["findings"].append(finding("statistical", f"Tukey HSD post-hoc: {len(sig)} of {len(res['post_hoc']['pairs'])} pairs differ at alpha {res['alpha']}" + (": " + ", ".join(f"{p['a']} vs {p['b']} (diff {fmt(p['difference'])}, p {fmt(p['p_value'])})" for p in sig[:6]) if sig else "") + ".", sid))
    out["calculations"].append(stat_calc(f"{res['test']} p-value", res["p_value"], "probability", f"{res['test']} statistic {fmt(res['statistic'])}", res, ds))
    if eff:
        out["calculations"].append(stat_calc(eff["name"], eff["value"], "standardised effect", eff["name"], {"magnitude": eff["magnitude"]}, ds))
    sizes = [v for v in res["n"].values() if isinstance(v, int)]
    if sizes and min(sizes) < 20:
        out["limitations"].append(f"Small sample (smallest group n = {min(sizes)}): low power; a non-significant result is weak evidence of no effect.")
    if not res["reject_null"]:
        out["next_steps"].append(step("validation_experiment", "If the effect matters, run a power analysis (hypothesis_test operation power) to see what sample size would detect a meaningful effect."))
    out["meta"] = {"headline": f"{res['test']}: p = {fmt(res['p_value'], 4)}" + (f", {eff['name']} {fmt(eff['value'], 3)} ({eff['magnitude']})" if eff else "") + (" — reject H0." if res["reject_null"] else " — H0 not rejected."), "result": res}
    return out


REGRESSION = obj({"dataset": DATASET_REF, "outcome": COLUMN, "predictors": COLUMNS, "alpha": ALPHA}, ["dataset", "outcome", "predictors"])


def regression(inputs: dict, state: TaskState) -> dict:
    ds = state.dataset(inputs["dataset"])
    o = column(ds, inputs["outcome"], NUMERIC)
    preds = [column(ds, p) for p in inputs["predictors"] if p != o]
    types = {c: m["type"] for c, m in ds.meta["columns"].items()}
    res = ols(ds.frame, o, preds, types, inputs.get("alpha", 0.05))
    out = start(state, ds)
    sid = [ds.source_id]
    out["findings"].append(finding("statistical", f"OLS regression of '{o}' on {', '.join(preds)} (n = {res['n']}, {res['rows_dropped_missing']} rows dropped for missing values): R² = {res['r_squared']:.4f}, adjusted R² = {res['adj_r_squared']:.4f}"
                                   + (f", F p = {fmt(res['f_p_value'], 4)}" if res["f_p_value"] is not None else "") + f", residual SE {fmt(res['residual_std_error'])}.", sid))
    for c in res["coefficients"]:
        if c["term"] == "intercept":
            continue
        out["findings"].append(finding("statistical", f"'{c['term']}': coefficient {fmt(c['estimate'])} (SE {fmt(c['std_error'])}, 95% CI {fmt(c['ci_low'])} to {fmt(c['ci_high'])}, p = {fmt(c['p_value'], 4)}) — "
                                       "expected change in the outcome per unit change, holding the other predictors fixed; an association, not a causal effect.", sid))
        out["calculations"].append(stat_calc(f"coef[{c['term']}]", c["estimate"], f"{o} per unit", "OLS: beta = (X'X)^-1 X'y", c, ds))
    d = res["diagnostics"]
    if d.get("heteroscedasticity") and not d["heteroscedasticity"]["ok"]:
        out["limitations"].append(f"Breusch-Pagan p = {fmt(d['heteroscedasticity']['p_value'])}: error variance is not constant, so standard errors and p-values are unreliable.")
    if d.get("multicollinearity_flag"):
        out["limitations"].append(f"High multicollinearity (VIF > 10) for {', '.join(d['multicollinearity_flag'])}: individual coefficients are unstable.")
    if d.get("residual_normality") and not d["residual_normality"]["ok"]:
        out["limitations"].append(f"Residuals are not normal (Shapiro-Wilk p = {fmt(d['residual_normality']['p_value'])}) and n < 100; interval estimates may be inaccurate.")
    out["calculations"].append(stat_calc("r_squared", res["r_squared"], "fraction of variance", "1 - SS_res/SS_tot", {k: v for k, v in res.items() if k != "coefficients"}, ds))
    out["verification"].append(check("regression_diagnostics", "passed", "Residual normality, Breusch-Pagan heteroscedasticity, VIF and condition number computed."))
    out["meta"] = {"headline": f"OLS: R² = {res['r_squared']:.3f} (adjusted {res['adj_r_squared']:.3f}) for '{o}'.", "regression": res}
    return out
