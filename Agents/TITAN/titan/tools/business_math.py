"""General commercial calculators. Formulas shared with ATLAS use ATLAS's conventions."""

from decimal import ROUND_CEILING, Decimal

from ..schemas import TaskError
from .common import (
    CALCULATED,
    base,
    check,
    deterministic,
    display,
    finding,
    nonnegative,
    number,
    positive,
    ratio,
    record,
    rounded,
)
from .contracts import BASIS, CCY, COUNT, NUM, PERIOD, STR, Tool, arr, obj, variant

NAME = {"type": "string", "minLength": 1, "maxLength": 60}


def gross_margin(a: dict, out: dict) -> None:
    revenue, cogs = number(a["revenue"]), nonnegative(a["cogs"], "Cost of goods sold")
    profit = record(out, a, "gross_profit", revenue - cogs, a["currency"], "revenue - cogs", a["basis"])
    margin = record(out, a, "gross_margin", ratio(profit, revenue, "revenue") * 100, "%", "(revenue - cogs) / revenue * 100", a["basis"])
    if margin < 0:
        out["risks"].append("Cost of goods sold exceeds revenue: each sale loses money before overheads.")


def contribution_margin(a: dict, out: dict) -> None:
    price, variable = positive(a["price"], "Price"), nonnegative(a["variable_cost"], "Variable cost")
    unit = record(out, a, "contribution_per_unit", price - variable, a["currency"] + "/unit", "price - variable_cost", a["basis"])
    record(out, a, "contribution_margin", unit / price * 100, "%", "(price - variable_cost) / price * 100", a["basis"])
    if unit <= 0:
        out["risks"].append("Each unit sold contributes nothing toward fixed costs.")


def break_even(a: dict, out: dict) -> None:
    price, variable, fixed = (nonnegative(a[k]) for k in ("price", "variable_cost", "fixed_cost"))
    contribution = record(out, a, "contribution_per_unit", price - variable, a["currency"] + "/unit", "price - variable_cost", "hypothetical")
    if contribution <= 0:
        out["risks"].append("An additional unit contributes zero or less toward fixed costs.")
        out["findings"].append(
            finding(
                "No positive sales volume can cover positive fixed costs at this price and cost."
                if fixed
                else "At zero volume the business breaks even. Additional sales cannot increase profit.",
                CALCULATED,
            )
        )
        return
    units = (fixed / contribution).to_integral_value(rounding=ROUND_CEILING)
    record(out, a, "break_even_units", units, "units", "ceil(fixed_cost / contribution_per_unit)", "hypothetical")
    record(out, a, "break_even_revenue", units * price, a["currency"], "break_even_units * price", "hypothetical")
    if not (units * contribution >= fixed and (units == 0 or (units - 1) * contribution < fixed)):
        raise TaskError("rounding", "Precision was insufficient to validate the break-even threshold.")
    out["verification"].append(
        check("whole_unit_threshold", "passed", "This volume covers fixed costs. One fewer unit falls short.")
    )
    out["assumptions"].append("Single product, whole units, constant unit price and costs over the period.")


def growth_rate(a: dict, out: dict) -> None:
    old, new = number(a["old"]), number(a["new"])
    record(out, a, "growth_rate", ratio(new - old, old, "starting value") * 100, "%", "(new - old) / old * 100", a["basis"])
    out["assumptions"].append("Both observations use the same unit, definition and interval basis.")


def cagr(a: dict, out: dict) -> None:
    start, end = positive(a["start"], "Starting value"), nonnegative(a["end"], "Ending value")
    periods = a["periods"]
    rate = ((end / start) ** (Decimal(1) / Decimal(periods)) - 1) * 100
    record(out, a, "compound_growth_rate", rate, f"% per {a['period']}", "((end / start) ^ (1 / periods) - 1) * 100", a["basis"])
    check_value = start * (1 + rate / 100) ** periods
    if abs(check_value - end) > max(Decimal("1e-9"), abs(end) * Decimal("1e-20")):
        raise TaskError("precision", "Compound growth could not be verified to the required precision.")
    out["verification"].append(check("compound_identity", "passed", "start * (1 + rate)^periods reproduces the ending value."))
    out["assumptions"].append("A constant compound rate is a smoothing summary. Actual period growth varied unless stated.")


def market_share(a: dict, out: dict) -> None:
    company, market = nonnegative(a["company_value"], "Company value"), number(a["market_value"])
    share = record(out, a, "market_share", ratio(company, market, "market value") * 100, "%", "company_value / market_value * 100", a["basis"])
    if share > 100:
        raise TaskError("inconsistent_inputs", "Company value exceeds the market total. Check definitions and units.")
    out["assumptions"].append(f"Company and market values both measure {a['unit']} over the same scope and period.")


def revenue_scenarios(a: dict, out: dict) -> None:
    names, revenues = set(), []
    for s in a["scenarios"]:
        if s["name"] in names:
            raise TaskError("scenario_names", "Give each scenario a distinct name.")
        names.add(s["name"])
        price = nonnegative(s["price"], "Price")
        frequency = positive(s.get("purchases_per_customer", 1), "Purchases per customer")
        revenue = Decimal(s["customers"]) * frequency * price
        revenues.append(revenue)
        record(
            out,
            dict(s, currency=a["currency"], period=a["period"]),
            s["name"] + " / revenue",
            revenue,
            f"{a['currency']} per {a['period']}",
            "customers * purchases_per_customer * price",
            "hypothetical",
        )
    if len(revenues) > 1:
        record(out, a, "revenue_spread", max(revenues) - min(revenues), a["currency"], "highest minus lowest scenario revenue", "hypothetical")
    out["assumptions"].append("Scenario volumes and prices are caller assumptions, not forecasts.")
    out["limitations"].append("Revenue scenarios exclude costs, cash timing, refunds and taxes. Use ATLAS for profit and cash projections.")


def scenario_comparison(a: dict, out: dict) -> None:
    names = [s["name"] for s in a["scenarios"]]
    if len(set(names)) != len(names):
        raise TaskError("scenario_names", "Give each scenario a distinct name.")
    for metric in a["metrics"]:
        values = {}
        for s in a["scenarios"]:
            if metric["name"] not in s["values"]:
                raise TaskError("missing_inputs", f"Scenario {s['name']} lacks {metric['name']}.")
            values[s["name"]] = number(s["values"][metric["name"]])
            record(out, {"scenario": s["name"], "metric": metric["name"], "value": s["values"][metric["name"]]}, f"{s['name']} / {metric['name']}", values[s["name"]], metric["unit"], "supplied value", a["basis"])
        best = (max if metric["higher_is_better"] else min)(values, key=lambda k: values[k])
        worst = (min if metric["higher_is_better"] else max)(values, key=lambda k: values[k])
        out["findings"].append(
            finding(
                f"On {metric['name']}, {best} is strongest ({display(values[best])} {metric['unit']}) and {worst} weakest ({display(values[worst])} {metric['unit']}).",
                CALCULATED,
            )
        )
    wins = {n: 0 for n in names}
    for metric in a["metrics"]:
        pick = max if metric["higher_is_better"] else min
        wins[pick(names, key=lambda n: number(next(s for s in a["scenarios"] if s["name"] == n)["values"][metric["name"]]))] += 1
    leaders = [n for n, w in wins.items() if w == max(wins.values())]
    if len(leaders) > 1 or max(wins.values()) < len(a["metrics"]):
        out["findings"].append(finding("No scenario dominates on every metric. The choice depends on how the metrics are weighted.", CALCULATED))
    out["limitations"].append(f"Metric values are {a['basis'].replace('_', ' ')} inputs; spread shows sensitivity, not probability.")


OPS = {
    "gross_margin": gross_margin,
    "contribution_margin": contribution_margin,
    "break_even": break_even,
    "growth_rate": growth_rate,
    "cagr": cagr,
    "market_share": market_share,
    "revenue_scenarios": revenue_scenarios,
    "scenario_comparison": scenario_comparison,
}


def run(args: dict) -> dict:
    out = base()
    a = {"basis": "user_supplied", **args}
    OPS[a["operation"]](a, out)
    if a["operation"] in {"gross_margin", "contribution_margin", "market_share", "growth_rate"}:
        last = out["calculations"][-1]
        out["findings"].append(finding(f"{last['name'].replace('_', ' ')} = {rounded(Decimal(last['value']))}{last['unit'] if last['unit'] == '%' else ' ' + last['unit']}.", CALCULATED))
    return out


OPT = {"basis": BASIS}
SCHEMA = {
    "oneOf": [
        variant("gross_margin", {"currency": CCY, "revenue": NUM, "cogs": NUM}, OPT),
        variant("contribution_margin", {"currency": CCY, "price": NUM, "variable_cost": NUM}, OPT),
        variant("break_even", {"currency": CCY, "price": NUM, "variable_cost": NUM, "fixed_cost": NUM}, OPT),
        variant("growth_rate", {"old": NUM, "new": NUM}, OPT),
        variant("cagr", {"start": NUM, "end": NUM, "periods": {"type": "integer", "minimum": 1, "maximum": 600}, "period": PERIOD}, OPT),
        variant("market_share", {"company_value": NUM, "market_value": NUM, "unit": STR}, OPT),
        variant(
            "revenue_scenarios",
            {
                "currency": CCY,
                "period": PERIOD,
                "scenarios": arr(
                    obj({"name": NAME, "customers": COUNT, "price": NUM, "purchases_per_customer": NUM}, ["name", "customers", "price"]),
                    12,
                ),
            },
            OPT,
        ),
        variant(
            "scenario_comparison",
            {
                "metrics": arr(obj({"name": NAME, "unit": STR, "higher_is_better": {"type": "boolean"}}), 12),
                "scenarios": arr(
                    obj({"name": NAME, "values": {"type": "object", "additionalProperties": NUM, "maxProperties": 12}}),
                    12,
                    2,
                ),
            },
            OPT,
        ),
    ]
}

TOOL = Tool(
    "business_calculator",
    "Gross and contribution margin, break-even, growth, CAGR, market share, revenue scenarios and scenario comparison.",
    SCHEMA,
    deterministic(run),
    category="calculation",
)
