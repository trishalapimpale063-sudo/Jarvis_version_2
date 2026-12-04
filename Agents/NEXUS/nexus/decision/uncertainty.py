"""Decisions under uncertainty: scenarios, regret, expected value, decision trees,
cost-benefit and one-variable / multi-variable sensitivity.

NEXUS never supplies probabilities. Expected values are computed only from probabilities
the caller provides with a declared basis, and are validated (each in [0, 1], summing
to 1). Scenarios are plausible conditions to test a decision against, not forecasts.
"""

import itertools
from fractions import Fraction
from typing import Any

from ..contracts import CCY, ID, NOTE, NUM, OBJECTIVE, PROB_BASIS, STR, arr, bundle, calc, check, enum, finding, obj, step, variant
from ..numeric import Expression, check_distribution, fmt, num, probability
from ..schemas import TaskError
from .matrix import MATRIX_FIELDS, weight_sensitivity

NAMED = obj({"id": ID, "name": STR}, ["id", "name"])
SCENARIO = obj(
    {
        "id": ID,
        "name": STR,
        "kind": enum("baseline", "optimistic", "adverse", "stress", "alternative"),
        "description": NOTE,
        "probability": NUM,
        "starting_conditions": NOTE,
        "assumptions": arr(NOTE, 10, 0),
        "key_variables": arr(STR, 10, 0),
        "required_resources": arr(NOTE, 10, 0),
        "responses": arr(NOTE, 10, 0),
    },
    ["id", "name"],
)
TABLE = {"type": "object", "maxProperties": 20, "additionalProperties": {"type": "object", "maxProperties": 12, "additionalProperties": NUM}}
SCENARIO_INPUT = obj(
    {
        "alternatives": arr(NAMED, 20, 2),
        "scenarios": arr(SCENARIO, 12, 2),
        "outcomes": TABLE,
        "model": obj({"expressions": {"type": "object", "maxProperties": 20, "additionalProperties": {"type": "string"}}, "scenario_values": {"type": "object", "maxProperties": 12}}),
        "objective": OBJECTIVE,
        "unit": STR,
        "probability_basis": PROB_BASIS,
        "outcome_basis": enum("user_supplied", "estimated", "illustrative"),
        "acceptable_threshold": NUM,
    },
    ["alternatives", "scenarios"],
)
REGRET_INPUT = obj(
    {"alternatives": arr(NAMED, 20, 2), "scenarios": arr(NAMED, 12, 2), "outcomes": TABLE, "objective": OBJECTIVE, "unit": STR},
    ["alternatives", "scenarios", "outcomes"],
)
EV_INPUT = obj(
    {
        "alternatives": arr(obj({"id": ID, "name": STR, "outcomes": arr(obj({"label": STR, "probability": NUM, "value": NUM}), 20, 1)}), 20, 1),
        "unit": STR,
        "objective": OBJECTIVE,
        "probability_basis": PROB_BASIS,
    },
    ["alternatives", "probability_basis"],
)
NODE = obj(
    {
        "id": ID,
        "type": enum("decision", "chance", "terminal"),
        "name": STR,
        "value": NUM,
        "branches": arr(obj({"label": STR, "to": ID, "probability": NUM, "cost": NUM}, ["label", "to"]), 10, 0),
    },
    ["id", "type"],
)
TREE_INPUT = obj({"root": ID, "nodes": arr(NODE, 200, 1), "objective": OBJECTIVE, "unit": STR, "probability_basis": PROB_BASIS}, ["root", "nodes"])
LINE = obj(
    {
        "name": STR,
        "amount": NUM,
        "frequency": enum("one_time", "monthly", "yearly"),
        "start_month": {"type": "integer", "minimum": 1, "maximum": 240},
        "end_month": {"type": "integer", "minimum": 1, "maximum": 240},
        "currency": CCY,
        "basis": enum("quoted", "measured", "estimated", "illustrative"),
    },
    ["name", "amount", "frequency"],
)
CBA_INPUT = obj(
    {
        "currency": CCY,
        "horizon_months": {"type": "integer", "minimum": 1, "maximum": 240},
        "discount_rate_annual": NUM,
        "options": arr(obj({"id": ID, "name": STR, "costs": arr(LINE, 30, 0), "benefits": arr(LINE, 30, 0), "intangibles": arr(NOTE, 10, 0)}, ["id", "name"]), 10, 1),
    },
    ["currency", "horizon_months", "options"],
)
VARIABLE = obj({"base": NUM, "low": NUM, "high": NUM, "unit": STR, "basis": enum("measured", "user_supplied", "estimated", "illustrative")}, ["base"])
MODEL_FIELDS = {
    "variables": {"type": "object", "minProperties": 1, "maxProperties": 12, "additionalProperties": VARIABLE},
    "alternatives": {"type": "object", "minProperties": 2, "maxProperties": 12, "additionalProperties": {"type": "string", "maxLength": 500}},
}
MODEL_OPTIONAL = {"objective": OBJECTIVE, "unit": STR}
SENSITIVITY_INPUT = {
    "oneOf": [
        variant("one_variable", {**MODEL_FIELDS, "variable": STR}, {**MODEL_OPTIONAL, "steps": {"type": "integer", "minimum": 2, "maximum": 200}}),
        variant("tornado", MODEL_FIELDS, MODEL_OPTIONAL),
        variant("weights", {k: MATRIX_FIELDS[k] for k in ("alternatives", "criteria", "scores")}, {**{k: v for k, v in MATRIX_FIELDS.items() if k not in ("alternatives", "criteria", "scores")}, "only": arr(STR, 20, 1)}),
    ]
}


def _better(objective: str) -> Any:
    return (lambda a, b: a > b) if objective == "maximize" else (lambda a, b: a < b)


def _best(values: dict[str, Fraction], objective: str, order: list[str]) -> str:
    key = (lambda a: (-values[a], order.index(a))) if objective == "maximize" else (lambda a: (values[a], order.index(a)))
    return sorted(values, key=key)[0]


def _table(inputs: dict) -> dict[str, dict[str, Fraction]]:
    alts = [a["id"] for a in inputs["alternatives"]]
    scens = [s["id"] for s in inputs["scenarios"]]
    for ids, what in ((alts, "alternative"), (scens, "scenario")):
        if len(set(ids)) != len(ids):
            raise TaskError("invalid_inputs", f"{what.title()} IDs must be unique.")
    if "outcomes" in inputs:
        out = inputs["outcomes"]
        missing = [f"{a}.{s}" for a in alts for s in scens if s not in out.get(a, {})]
        if missing:
            raise TaskError("missing_inputs", f"Outcomes are missing for {', '.join(missing[:10])}. NEXUS does not fill in outcome values.")
        return {a: {s: num(out[a][s], f"outcome {a}.{s}") for s in scens} for a in alts}
    model = inputs.get("model")
    if not model:
        raise TaskError("missing_inputs", "Supply an outcomes table or a model (expressions plus scenario_values).")
    values = model["scenario_values"]
    names: set[str] = set()
    for s in scens:
        if not isinstance(values.get(s), dict):
            raise TaskError("missing_inputs", f"model.scenario_values needs values for scenario {s}.")
        names |= set(values[s])
    table = {}
    for a in alts:
        if a not in model["expressions"]:
            raise TaskError("missing_inputs", f"model.expressions needs an expression for {a}.")
        expr = Expression(model["expressions"][a], names)
        table[a] = {}
        for s in scens:
            env = {k: num(v, f"{s}.{k}") for k, v in values[s].items()}
            missing = expr.names - set(env)
            if missing:
                raise TaskError("missing_inputs", f"Scenario {s} lacks variables {', '.join(sorted(missing))}.")
            table[a][s] = expr(env)
    return table


def regret_table(table: dict, scens: list[str], objective: str) -> dict[str, dict[str, Fraction]]:
    best = {s: (max if objective == "maximize" else min)(table[a][s] for a in table) for s in scens}
    return {a: {s: abs(best[s] - table[a][s]) for s in scens} for a in table}


def scenario_comparator(inputs: dict) -> dict:
    objective = inputs.get("objective", "maximize")
    unit = inputs.get("unit", "units")
    alts = [a["id"] for a in inputs["alternatives"]]
    names = {a["id"]: a["name"] for a in inputs["alternatives"]}
    scen = {s["id"]: s for s in inputs["scenarios"]}
    scens = list(scen)
    table = _table(inputs)
    basis = "hypothetical" if inputs.get("outcome_basis") in {"illustrative", "estimated"} else "user_supplied"
    out = bundle()
    picks: dict[str, str] = {}
    for s in scens:
        col = {a: table[a][s] for a in alts}
        b = _best(col, objective, alts)
        out["findings"].append(finding("calculated", f"Scenario '{scen[s]['name']}': best option is {names[b]} ({fmt(col[b])} {unit}).", ["task-input", "nexus-method"]))
    worst = {a: (min if objective == "maximize" else max)(table[a].values()) for a in alts}
    picks["maximin"] = _best(worst, objective, alts)
    regret = regret_table(table, scens, objective)
    max_regret = {a: max(regret[a].values()) for a in alts}
    picks["minimax_regret"] = sorted(alts, key=lambda a: (max_regret[a], alts.index(a)))[0]
    for a in alts:
        out["calculations"].append(
            calc(
                f"scenario_profile:{a}",
                fmt(worst[a]),
                f"{unit} (worst case)",
                "worst case = min (maximize) or max (minimize) across scenarios; regret = |best in scenario - outcome|",
                {"outcomes": {scen[s]["name"]: fmt(table[a][s]) for s in scens}, "regret": {scen[s]["name"]: fmt(regret[a][s]) for s in scens}, "max_regret": fmt(max_regret[a])},
                basis,
                ["task-input", "nexus-method"],
            )
        )
    out["findings"].append(finding("calculated", f"Best worst-case option (maximin): {names[picks['maximin']]} ({fmt(worst[picks['maximin']])} {unit}).", ["nexus-method"]))
    out["findings"].append(finding("calculated", f"Smallest maximum regret (minimax regret): {names[picks['minimax_regret']]} (max regret {fmt(max_regret[picks['minimax_regret']])} {unit}).", ["nexus-method"]))
    probs = {s: scen[s].get("probability") for s in scens}
    if all(p is not None for p in probs.values()):
        if "probability_basis" not in inputs:
            raise TaskError("missing_inputs", "State probability_basis (user_supplied, estimated or illustrative) when scenarios carry probabilities.")
        ps = {s: probability(probs[s], f"probability of {s}") for s in scens}
        check_distribution(list(ps.values()), "scenarios")
        ev = {a: sum((ps[s] * table[a][s] for s in scens), Fraction(0)) for a in alts}
        picks["expected_value"] = _best(ev, objective, alts)
        for a in alts:
            out["calculations"].append(calc(f"expected_value:{a}", fmt(ev[a]), unit, "EV = sum_s p_s * outcome_s", {scen[s]["name"]: fmt(ps[s]) for s in scens}, "hypothetical" if inputs["probability_basis"] != "user_supplied" else basis, ["task-input", "nexus-method"]))
        out["findings"].append(finding("calculated", f"Highest probability-weighted outcome: {names[picks['expected_value']]} ({fmt(ev[picks['expected_value']])} {unit}) using {inputs['probability_basis']} probabilities.", ["task-input", "nexus-method"]))
        if inputs["probability_basis"] != "user_supplied":
            out["limitations"].append("Scenario probabilities are estimates or illustrations, not calibrated forecasts; the expected value inherits that uncertainty.")
    elif any(p is not None for p in probs.values()):
        raise TaskError("invalid_probability", "Either every scenario carries a probability or none does.")
    else:
        out["limitations"].append("No scenario probabilities were supplied, so NEXUS compared options with decision rules that need none (maximin, minimax regret). It did not invent probabilities.")
    if "acceptable_threshold" in inputs:
        t = num(inputs["acceptable_threshold"], "acceptable_threshold")
        ok = _better(objective)
        robust = [a for a in alts if all(ok(table[a][s], t) or table[a][s] == t for s in scens)]
        out["findings"].append(
            finding("calculated", f"Options acceptable in every scenario (threshold {fmt(t)} {unit}): {', '.join(names[a] for a in robust) or 'none'}.", ["task-input", "nexus-method"])
        )
        picks["acceptable_everywhere"] = robust[0] if len(robust) == 1 else ""
    chosen = {v for k, v in picks.items() if k != "acceptable_everywhere" and v}
    robust_choice = len(chosen) == 1
    out["findings"].append(
        finding(
            "analysis",
            f"Decision rules agree on {names[next(iter(chosen))]}: the choice is robust across the scenarios supplied."
            if robust_choice
            else "Decision rules disagree (" + ", ".join(f"{k.replace('_', ' ')}: {names[v]}" for k, v in picks.items() if v and k != "acceptable_everywhere") + "). The choice depends on your attitude to downside risk.",
            ["nexus-method"],
        )
    )
    out["verification"].append(check("scenario_rule_agreement", "passed" if robust_choice else "qualified", "All decision rules select the same option." if robust_choice else "Rules select different options."))
    for s in scens:
        if not scen[s].get("assumptions"):
            out["findings"].append(finding("missing", f"Scenario '{scen[s]['name']}' lists no assumptions; record what has to be true for it to occur.", ["task-input"]))
    out["limitations"].append("Scenarios are plausible conditions to test a decision against, not predictions of which will occur.")
    out["meta"] = {"picks": picks, "robust": robust_choice, "table": table}
    return out


def regret_matrix(inputs: dict) -> dict:
    objective = inputs.get("objective", "maximize")
    unit = inputs.get("unit", "units")
    alts = [a["id"] for a in inputs["alternatives"]]
    names = {a["id"]: a["name"] for a in inputs["alternatives"]}
    snames = {s["id"]: s["name"] for s in inputs["scenarios"]}
    table = _table(inputs)
    regret = regret_table(table, list(snames), objective)
    out = bundle()
    for a in alts:
        mr = max(regret[a].values())
        out["calculations"].append(calc(f"max_regret:{a}", fmt(mr), unit, "regret_as = |best_s - outcome_as|; max over scenarios", {snames[s]: fmt(regret[a][s]) for s in snames}, "user_supplied", ["task-input", "nexus-method"]))
    pick = sorted(alts, key=lambda a: (max(regret[a].values()), alts.index(a)))[0]
    out["findings"].append(finding("calculated", f"Minimax-regret choice: {names[pick]} (worst regret {fmt(max(regret[pick].values()))} {unit}).", ["task-input", "nexus-method"]))
    out["meta"] = {"pick": pick}
    return out


def expected_value(inputs: dict) -> dict:
    unit = inputs.get("unit", "units")
    objective = inputs.get("objective", "maximize")
    out = bundle()
    ev: dict[str, Fraction] = {}
    order = [a["id"] for a in inputs["alternatives"]]
    names = {a["id"]: a["name"] for a in inputs["alternatives"]}
    basis = "user_supplied" if inputs["probability_basis"] == "user_supplied" else "hypothetical"
    for a in inputs["alternatives"]:
        ps = [probability(o["probability"], f"probability of {a['id']}/{o['label']}") for o in a["outcomes"]]
        check_distribution(ps, a["id"])
        vs = [num(o["value"], f"value of {a['id']}/{o['label']}") for o in a["outcomes"]]
        mean = sum((p * v for p, v in zip(ps, vs, strict=True)), Fraction(0))
        var = sum((p * (v - mean) ** 2 for p, v in zip(ps, vs, strict=True)), Fraction(0))
        loss = sum((p for p, v in zip(ps, vs, strict=True) if v < 0), Fraction(0))
        ev[a["id"]] = mean
        out["calculations"].append(
            calc(
                f"expected_value:{a['id']}",
                fmt(mean),
                unit,
                "EV = sum p_i v_i; SD = sqrt(sum p_i (v_i - EV)^2); P(loss) = sum p_i where v_i < 0",
                {"sd": f"{float(var) ** 0.5:.6g}", "worst": fmt(min(vs)), "best": fmt(max(vs)), "p_loss": fmt(loss)},
                basis,
                ["task-input", "nexus-method"],
            )
        )
        out["findings"].append(
            finding("calculated", f"{a['name']}: expected value {fmt(mean)} {unit}, range {fmt(min(vs))} to {fmt(max(vs))}, probability of a negative outcome {fmt(loss * 100, 2)}%.", ["task-input", "nexus-method"])
        )
    if len(ev) > 1:
        best = _best(ev, objective, order)
        out["findings"].append(finding("analysis", f"{names[best]} has the best expected value. Expected value ignores how bad the worst case is; compare the ranges if a loss would be hard to absorb.", ["nexus-method"]))
    if inputs["probability_basis"] != "user_supplied":
        out["limitations"].append(f"Probabilities are {inputs['probability_basis']}; expected values are only as reliable as those inputs and are not calibrated forecasts.")
    out["meta"] = {"ev": ev}
    return out


def decision_tree(inputs: dict) -> dict:
    nodes = {n["id"]: n for n in inputs["nodes"]}
    if len(nodes) != len(inputs["nodes"]):
        raise TaskError("invalid_inputs", "Decision-tree node IDs must be unique.")
    if inputs["root"] not in nodes:
        raise TaskError("invalid_inputs", "The root node does not exist.")
    objective = inputs.get("objective", "maximize")
    unit = inputs.get("unit", "units")
    for n in nodes.values():
        br = n.get("branches", [])
        if n["type"] == "terminal":
            if "value" not in n or br:
                raise TaskError("invalid_inputs", f"Terminal node {n['id']} needs a value and no branches.")
            continue
        if not br:
            raise TaskError("invalid_inputs", f"{n['type'].title()} node {n['id']} needs branches.")
        for b in br:
            if b["to"] not in nodes:
                raise TaskError("invalid_inputs", f"Branch {b['label']} of {n['id']} points to unknown node {b['to']}.")
        if n["type"] == "chance":
            if any("probability" not in b for b in br):
                raise TaskError("invalid_probability", f"Every branch of chance node {n['id']} needs a probability.")
            if "probability_basis" not in inputs:
                raise TaskError("missing_inputs", "State probability_basis for chance-node probabilities.")
            check_distribution([probability(b["probability"], f"{n['id']}/{b['label']}") for b in br], n["id"])
        elif any("probability" in b for b in br):
            raise TaskError("invalid_inputs", f"Decision node {n['id']} cannot carry probabilities; the decision-maker chooses.")
    values: dict[str, Fraction] = {}
    policy: dict[str, str] = {}
    sign = 1 if objective == "maximize" else -1

    def roll(nid: str, path: tuple[str, ...]) -> Fraction:
        if nid in path:
            raise TaskError("cycle", f"The tree contains a cycle through {nid}.")
        if len(path) > 12:
            raise TaskError("invalid_inputs", "The tree is deeper than 12 levels.")
        if nid in values:
            return values[nid]
        n = nodes[nid]
        if n["type"] == "terminal":
            v = num(n["value"], f"value of {nid}")
        else:
            opts = []
            for b in n["branches"]:
                child = roll(b["to"], (*path, nid)) - sign * num(b.get("cost", 0), f"cost on {nid}/{b['label']}")
                opts.append((b, child))
            if n["type"] == "chance":
                v = sum((num(b["probability"]) * c for b, c in opts), Fraction(0))
            else:
                b, v = max(opts, key=lambda t: sign * t[1])
                policy[nid] = b["label"]
        values[nid] = v
        return v

    root = roll(inputs["root"], ())
    unreachable = set(nodes) - set(values)
    out = bundle()
    path, nid = [], inputs["root"]
    while nodes[nid]["type"] == "decision":
        label = policy[nid]
        path.append(f"{nodes[nid].get('name', nid)} → {label}")
        nid = next(b["to"] for b in nodes[nid]["branches"] if b["label"] == label)
    out["calculations"].append(
        calc("decision_tree_root_value", fmt(root), unit, "roll back: chance = sum p*(child - cost); decision = best(child - cost)", {"policy": policy, "node_values": {k: fmt(v) for k, v in values.items()}}, "hypothetical" if inputs.get("probability_basis") not in (None, "user_supplied") else "user_supplied", ["task-input", "nexus-method"])
    )
    out["findings"].append(finding("calculated", f"Optimal policy: {'; '.join(path) or 'no decision nodes'}. Expected value at the root: {fmt(root)} {unit}.", ["task-input", "nexus-method"]))
    if unreachable:
        out["findings"].append(finding("missing", f"Nodes not reachable from the root were ignored: {', '.join(sorted(unreachable))}.", ["task-input"]))
    out["meta"] = {"root": root, "policy": policy}
    return out


def _flows(line: dict, horizon: int, currency: str) -> dict[int, Fraction]:
    if line.get("currency", currency) != currency:
        raise TaskError("unit_mismatch", f"Line '{line['name']}' is in {line['currency']} but the analysis uses {currency}. Convert it first (ATLAS can help).")
    amount = num(line["amount"], line["name"])
    if amount < 0:
        raise TaskError("invalid_inputs", f"Line '{line['name']}' has a negative amount; list it as a cost or benefit instead.")
    start, end = line.get("start_month", 1), line.get("end_month", horizon)
    if end < start:
        raise TaskError("invalid_inputs", f"Line '{line['name']}' ends before it starts.")
    months = {"one_time": [start], "monthly": range(start, end + 1), "yearly": range(start, end + 1, 12)}[line["frequency"]]
    return {m: amount for m in months if m <= horizon}


def cost_benefit(inputs: dict) -> dict:
    ccy, horizon = inputs["currency"], inputs["horizon_months"]
    rate = num(inputs["discount_rate_annual"], "discount_rate_annual") if "discount_rate_annual" in inputs else None
    if rate is not None and not 0 <= rate <= 1:
        raise TaskError("invalid_inputs", "discount_rate_annual must be between 0 and 1 (e.g. 0.1 for 10%).")
    out = bundle()
    summary: dict[str, dict] = {}
    soft = False
    for opt in inputs["options"]:
        net = [Fraction(0)] * (horizon + 1)
        tc = tb = Fraction(0)
        for kind, sign in (("costs", -1), ("benefits", 1)):
            for line in opt.get(kind, []):
                soft |= line.get("basis") in {"estimated", "illustrative"}
                for m, v in _flows(line, horizon, ccy).items():
                    net[m] += sign * v
                    if sign < 0:
                        tc += v
                    else:
                        tb += v
        cum, payback = Fraction(0), None
        for m in range(1, horizon + 1):
            cum += net[m]
            if payback is None and cum >= 0 and any(net[1 : m + 1]):
                payback = m
        npv = None
        if rate is not None:
            r = 1 + rate / 12
            npv = sum((net[m] / r**m for m in range(1, horizon + 1)), Fraction(0))
        inputs_used = {"total_costs": fmt(tc, 2), "total_benefits": fmt(tb, 2), "horizon_months": horizon}
        out["calculations"].append(calc(f"net_benefit:{opt['id']}", fmt(tb - tc, 2), ccy, "sum(benefits) - sum(costs) over the horizon", inputs_used, "user_supplied", ["task-input", "nexus-method"]))
        if tc > 0:
            out["calculations"].append(calc(f"benefit_cost_ratio:{opt['id']}", fmt(tb / tc, 4), "ratio", "sum(benefits) / sum(costs)", inputs_used, "user_supplied", ["task-input", "nexus-method"]))
        else:
            out["limitations"].append(f"{opt['name']}: benefit-cost ratio is undefined because total cost is zero.")
        if npv is not None:
            out["calculations"].append(calc(f"npv:{opt['id']}", fmt(npv, 2), ccy, "NPV = sum_m net_m / (1 + r/12)^m (nominal annual rate, monthly compounding)", {"annual_rate": fmt(rate), **inputs_used}, "user_supplied", ["task-input", "nexus-method"]))
        text = f"{opt['name']}: costs {fmt(tc, 2)} {ccy}, benefits {fmt(tb, 2)} {ccy}, net {fmt(tb - tc, 2)} {ccy} over {horizon} months"
        text += f"; payback in month {payback}" if payback else "; no payback within the horizon"
        if npv is not None:
            text += f"; NPV {fmt(npv, 2)} {ccy}"
        out["findings"].append(finding("calculated", text + ".", ["task-input", "nexus-method"]))
        if opt.get("intangibles"):
            out["findings"].append(finding("analysis", f"{opt['name']} also has unquantified effects: {'; '.join(opt['intangibles'])}. They are not in the totals.", ["task-input"]))
        summary[opt["id"]] = {"net": tb - tc, "npv": npv, "payback": payback, "name": opt["name"]}
    if soft:
        out["limitations"].append("Some amounts are estimates or illustrations; totals are not quotes or measurements.")
    if len(summary) > 1:
        key = "npv" if rate is not None else "net"
        best = max(summary, key=lambda k: summary[k][key])
        out["findings"].append(finding("analysis", f"Highest {'NPV' if key == 'npv' else 'net benefit'}: {summary[best]['name']}. Check the unquantified effects and reversibility before treating this as the decision.", ["nexus-method"]))
    out["meta"] = summary
    return out


# --------------------------------------------------------------------------- sensitivity


def _model(inputs: dict) -> tuple[dict[str, Expression], dict[str, dict]]:
    variables = inputs["variables"]
    exprs = {a: Expression(e, set(variables)) for a, e in inputs["alternatives"].items()}
    return exprs, variables


def _eval_all(exprs: dict[str, Expression], env: dict[str, Fraction]) -> dict[str, Fraction]:
    return {a: e(env) for a, e in exprs.items()}


def _bounds(var: dict, name: str) -> tuple[Fraction, Fraction, Fraction]:
    if "low" not in var or "high" not in var:
        raise TaskError("missing_inputs", f"Variable {name} needs low and high values for this analysis.")
    lo, base, hi = num(var["low"], f"{name}.low"), num(var["base"], f"{name}.base"), num(var["high"], f"{name}.high")
    if not lo <= base <= hi or lo == hi:
        raise TaskError("invalid_inputs", f"Variable {name} needs low <= base <= high with low < high.")
    return lo, base, hi


def one_variable(inputs: dict) -> dict:
    exprs, variables = _model(inputs)
    name = inputs["variable"]
    if name not in variables:
        raise TaskError("invalid_inputs", f"Unknown variable {name}.")
    lo, base, hi = _bounds(variables[name], name)
    objective = inputs.get("objective", "maximize")
    order = list(exprs)
    env = {k: num(v["base"], k) for k, v in variables.items()}
    n = inputs.get("steps", 20)
    xs = [lo + (hi - lo) * i / n for i in range(n + 1)]
    leaders = []
    for x in xs:
        vals = _eval_all(exprs, {**env, name: x})
        leaders.append((x, _best(vals, objective, order), vals))
    base_leader = _best(_eval_all(exprs, env), objective, order)
    breaks = []
    for (x0, a, _), (x1, b, _) in itertools.pairwise(leaders):
        if a == b:
            continue

        def diff(x: Fraction, a: str = a, b: str = b) -> Fraction:
            return exprs[a]({**env, name: x}) - exprs[b]({**env, name: x})

        d0, d1, dm = diff(x0), diff(x1), diff((x0 + x1) / 2)
        if d1 != d0 and dm == (d0 + d1) / 2:
            root, exact = x0 - d0 * (x1 - x0) / (d1 - d0), True
        else:
            left, right = x0, x1
            for _ in range(60):
                mid = (left + right) / 2
                if (diff(mid) > 0) == (d0 > 0):
                    left = mid
                else:
                    right = mid
            root, exact = (left + right) / 2, False
        breaks.append((root, a, b, exact))
    out = bundle()
    var_unit = variables[name].get("unit", "")
    for root, a, b, exact in breaks:
        out["findings"].append(
            finding("calculated", f"At {name} {'=' if exact else '≈'} {fmt(root)} {var_unit} the preferred option switches from {a} to {b} (base value {fmt(base)}).".replace("  ", " "), ["task-input", "nexus-method"])
        )
    if not breaks:
        out["findings"].append(finding("calculated", f"{base_leader} remains preferred for every {name} from {fmt(lo)} to {fmt(hi)} {var_unit}.".replace("  ", " "), ["task-input", "nexus-method"]))
    out["calculations"].append(
        calc(
            f"sensitivity:{name}",
            str(len(breaks)),
            "preference switches in range",
            f"evaluate each alternative at {n + 1} points of {name}; exact root when linear, else 60-step bisection",
            {"range": [fmt(lo), fmt(hi)], "breakpoints": [fmt(r) for r, *_ in breaks], "leaders": sorted({lead for _, lead, _ in leaders})},
            "hypothetical" if variables[name].get("basis") in {"estimated", "illustrative"} else "user_supplied",
            ["task-input", "nexus-method"],
        )
    )
    nearest = min((abs(r - base) for r, *_ in breaks), default=None)
    fragile = nearest is not None and nearest <= (hi - lo) / 5
    out["verification"].append(check(f"robustness:{name}", "qualified" if fragile else "passed", f"A switch occurs within {fmt(nearest)} of the base value." if fragile else "No switch near the base value."))
    if fragile:
        out["next_steps"].append(step("validation_experiment", f"Measure {name} more precisely: the preferred option changes at {fmt(breaks[0][0])}, close to the assumed {fmt(base)}."))
    out["meta"] = {"breakpoints": breaks, "leader": base_leader, "fragile": fragile}
    return out


def tornado(inputs: dict) -> dict:
    exprs, variables = _model(inputs)
    objective, unit = inputs.get("objective", "maximize"), inputs.get("unit", "units")
    order = list(exprs)
    env = {k: num(v["base"], k) for k, v in variables.items()}
    base_vals = _eval_all(exprs, env)
    leader = _best(base_vals, objective, order)
    out = bundle()
    rows = []
    for name, var in variables.items():
        if "low" not in var or "high" not in var:
            out["limitations"].append(f"{name} has no low/high range and was held at its base value.")
            continue
        lo, _, hi = _bounds(var, name)
        v_lo, v_hi = _eval_all(exprs, {**env, name: lo}), _eval_all(exprs, {**env, name: hi})
        flips = {_best(v_lo, objective, order), _best(v_hi, objective, order)} - {leader}
        rows.append((abs(v_hi[leader] - v_lo[leader]), name, v_lo[leader], v_hi[leader], flips))
    if not rows:
        raise TaskError("missing_inputs", "Tornado analysis needs at least one variable with low and high values.")
    rows.sort(key=lambda r: -r[0])
    for swing, name, a, b, flips in rows:
        out["calculations"].append(
            calc(f"swing:{name}", fmt(swing), unit, f"|outcome of {leader} at high - at low|, other variables at base", {"at_low": fmt(a), "at_high": fmt(b), "changes_choice_to": sorted(flips)}, "user_supplied", ["task-input", "nexus-method"])
        )
    top = rows[0]
    out["findings"].append(finding("calculated", f"Most influential variable for {leader}: {top[1]} (swing {fmt(top[0])} {unit}). Order: {', '.join(r[1] for r in rows)}.", ["task-input", "nexus-method"]))
    flipping = [r[1] for r in rows if r[4]]
    if flipping:
        out["findings"].append(finding("analysis", f"At the edge of their ranges, {', '.join(flipping)} change the preferred option. Validate these first.", ["nexus-method"]))
    ranged = [r[1] for r in rows]
    corners = None
    if len(ranged) <= 8:
        winners: dict[str, int] = {}
        best_case = worst_case = None
        for combo in itertools.product((0, 1), repeat=len(ranged)):
            e = dict(env)
            for bit, name in zip(combo, ranged, strict=True):
                lo, _, hi = _bounds(variables[name], name)
                e[name] = hi if bit else lo
            vals = _eval_all(exprs, e)
            w = _best(vals, objective, order)
            winners[w] = winners.get(w, 0) + 1
            v = vals[leader]
            if best_case is None or (v > best_case if objective == "maximize" else v < best_case):
                best_case = v
            if worst_case is None or (v < worst_case if objective == "maximize" else v > worst_case):
                worst_case = v
        corners = winners
        total = 2 ** len(ranged)
        out["calculations"].append(
            calc("corner_analysis", f"{winners.get(leader, 0)}/{total}", "combinations where the base choice still wins", "evaluate every low/high combination of ranged variables", {"winners": winners, "best_case": fmt(best_case), "adverse_case": fmt(worst_case)}, "user_supplied", ["task-input", "nexus-method"])
        )
        out["findings"].append(
            finding(
                "calculated",
                f"Across all {total} best/adverse combinations, {leader} wins {winners.get(leader, 0)}; its outcome ranges from {fmt(worst_case)} to {fmt(best_case)} {unit}.",
                ["task-input", "nexus-method"],
            )
        )
    else:
        out["limitations"].append("More than 8 ranged variables: combination analysis skipped to bound computation; one-at-a-time swings are reported.")
    robust = not flipping and (corners is None or set(corners) == {leader})
    out["verification"].append(check("multi_variable_robustness", "passed" if robust else "qualified", "The preferred option never changes within the stated ranges." if robust else "The preferred option changes within the stated ranges."))
    out["meta"] = {"leader": leader, "ranking": [r[1] for r in rows], "robust": robust, "flipping": flipping}
    return out


def sensitivity(inputs: dict) -> dict:
    op = inputs["operation"]
    if op == "one_variable":
        return one_variable(inputs)
    if op == "tornado":
        return tornado(inputs)
    matrix = {k: v for k, v in inputs.items() if k not in ("operation", "only")}
    return weight_sensitivity(matrix, inputs.get("only"))
