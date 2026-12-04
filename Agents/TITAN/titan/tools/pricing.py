"""Pricing scenarios. Separates willingness-to-pay evidence, competitor observations,
hypothetical scenarios and cost constraints. Never declares an optimal price."""

from datetime import date
from decimal import ROUND_CEILING, Context, Decimal, localcontext
from typing import Any

from ..schemas import TaskError
from .common import (
    ASSUMPTION,
    CALCULATED,
    INPUT,
    METHOD,
    PARTIAL,
    RECOMMENDATION,
    SUPPORTED,
    UNVERIFIED,
    add_source,
    base,
    check,
    citation_source,
    display,
    finding,
    median,
    nonnegative,
    number,
    percent,
    positive,
    quant,
    record,
    weakest,
)
from .contracts import BASIS, CCY, COUNT, DATE, HTTPS, NUM, PERIOD, QUANT, WTP, Tool, arr, obj, variant

NAME = {"type": "string", "minLength": 1, "maxLength": 60}
STRENGTH = {
    "paid": ("behavioural", SUPPORTED),
    "preorder": ("behavioural", SUPPORTED),
    "stated_in_interview": ("stated", UNVERIFIED),
    "survey": ("stated", UNVERIFIED),
    "competitor_price": ("reference point", PARTIAL),
    "guess": ("assumption", ASSUMPTION),
}


def cost_plus(a: dict, out: dict, ctx: Any) -> None:
    cost, markup = nonnegative(a["unit_cost"], "Unit cost"), nonnegative(a["markup_pct"], "Markup")
    price = record(out, a, "cost_plus_price", cost * (1 + markup / 100), a["currency"], "unit_cost * (1 + markup_pct / 100)", a["basis"])
    if price > 0:
        record(out, a, "gross_margin_at_price", (price - cost) / price * 100, "%", "(price - unit_cost) / price * 100", a["basis"])
    out["findings"].append(finding("Cost-plus sets a price floor from your costs. It ignores what customers value and what alternatives cost them.", RECOMMENDATION, ["titan-method"]))


def value_based(a: dict, out: dict, ctx: Any) -> None:
    ref, rb, rr = quant(out, a["reference_price"], "Next-best alternative price")
    diff, db, dr = quant(out, a["differentiation_value"], "Differentiation value")
    low, high = percent(a["capture_low_pct"], "Low capture share"), percent(a["capture_high_pct"], "High capture share")
    if low > high:
        raise TaskError("range_order", "The low capture share must not exceed the high capture share.")
    basis, refs = weakest(rb, db), rr + dr
    evc = record(out, a, "economic_value_to_customer", ref + diff, a["currency"], "reference_price + differentiation_value", basis, refs)
    record(out, a, "value_price_low", ref + diff * low / 100, a["currency"], "reference_price + differentiation_value * capture_low_pct / 100", basis, refs)
    record(out, a, "value_price_high", ref + diff * high / 100, a["currency"], "reference_price + differentiation_value * capture_high_pct / 100", basis, refs)
    if diff < 0:
        out["risks"].append("Differentiation value is negative: customers see the offer as worse than the alternative.")
    out["findings"].append(
        finding(
            f"Economic value to customer is {display(evc)} {a['currency']} on these inputs. The capture range is a judgement; test it with real offers.",
            ASSUMPTION if basis == "hypothetical" else PARTIAL,
            refs,
        )
    )


def competitor_based(a: dict, out: dict, ctx: Any) -> None:
    today: date = ctx.today if ctx is not None else date.today()
    max_age = ctx.max_age_days if ctx is not None else 120
    usable = []
    for o in a["observations"]:
        refs = ["task-input"]
        if "url" in o:
            refs.append(add_source(out, citation_source({"name": f"{o['name']} public pricing", "url": o["url"], "date": o["observed_on"]})))
        try:
            age = (today - date.fromisoformat(o["observed_on"])).days
        except ValueError as exc:
            raise TaskError("date", "Use ISO dates (YYYY-MM-DD) for observed_on.") from exc
        if age < 0:
            raise TaskError("date", f"{o['name']} has an observation date in the future.")
        if age > max_age:
            out["verification"].append(check("stale_price", "qualified", f"{o['name']}'s price was observed {age} days ago (limit {max_age}). Re-check before relying on it."))
        if o["currency"] != a["currency"] or o["period"] != a["period"]:
            out["limitations"].append(f"Excluded {o['name']}: price is in {o['currency']} per {o['period']}, not {a['currency']} per {a['period']}. No currency or period conversion is applied.")
            continue
        if "url" not in o:
            out["verification"].append(check("price_source", "qualified", f"{o['name']}'s price has no public URL. Treat it as unverified."))
        usable.append((nonnegative(o["amount"], "Competitor price"), o["name"], refs))
    if not usable:
        raise TaskError("no_comparable_prices", "No competitor price shares the requested currency and period.")
    prices = [p for p, _, _ in usable]
    refs = sorted({r for _, _, rs in usable for r in rs})
    unit = f"{a['currency']} (one-time)" if a["period"] == "one_time" else f"{a['currency']} per {a['period']}"
    for name, value in (("competitor_min", min(prices)), ("competitor_median", median(prices)), ("competitor_max", max(prices))):
        record(out, {"observations": a["observations"]}, name, value, unit, name.split("_")[1] + " of comparable observed prices", "user_supplied", refs)
    if "our_price" in a:
        ours = nonnegative(a["our_price"], "Proposed price")
        mid = median(prices)
        if mid > 0:
            record(out, a, "price_index_vs_median", ours / mid * 100, "% of median", "our_price / competitor_median * 100", "hypothetical")
        position = "below the lowest" if ours < min(prices) else "above the highest" if ours > max(prices) else "within the range of"
        out["findings"].append(finding(f"The proposed price is {position} observed competitor prices. Price position needs a matching value story: premium prices require evidence of greater value; discount prices require a cost advantage.", CALCULATED, refs))
    out["findings"].append(finding(f"{len(usable)} competitor price observation(s) are comparable. They show customers' reference points, not willingness to pay for your offer.", PARTIAL, refs))


def tiered(a: dict, out: dict, ctx: Any) -> None:
    mix_total = Decimal(0)
    blended_price = blended_cost = Decimal(0)
    for t in a["tiers"]:
        price, cost = nonnegative(t["price"], "Tier price"), nonnegative(t["unit_cost"], "Tier cost")
        if price > 0:
            record(out, t, t["name"] + " / gross_margin", (price - cost) / price * 100, "%", "(price - unit_cost) / price * 100", a["basis"])
        if price < cost:
            out["risks"].append(f"Tier {t['name']} is priced below its unit cost.")
        if "mix_pct" in t:
            share = percent(t["mix_pct"], "Tier mix")
            mix_total += share
            blended_price += price * share / 100
            blended_cost += cost * share / 100
    if any("mix_pct" in t for t in a["tiers"]):
        if mix_total != 100:
            raise TaskError("mix_total", "Tier mix percentages must sum to 100.")
        record(out, a, "blended_revenue_per_customer", blended_price, f"{a['currency']} per {a['period']}", "sum(price * mix_pct / 100)", "hypothetical")
        if blended_price > 0:
            record(out, a, "blended_gross_margin", (blended_price - blended_cost) / blended_price * 100, "%", "(blended_price - blended_cost) / blended_price * 100", "hypothetical")
        out["assumptions"].append("Tier mix is a hypothesis until real purchase data exists.")
    prices = [number(t["price"]) for t in a["tiers"]]
    if prices != sorted(prices):
        out["verification"].append(check("tier_order", "qualified", "Tiers are not listed in ascending price. Check that higher tiers add proportionate value."))


def discount(a: dict, out: dict, ctx: Any) -> None:
    price, cost = positive(a["price"], "Price"), nonnegative(a["unit_variable_cost"], "Variable cost")
    d = percent(a["discount_pct"], "Discount")
    m = record(out, a, "contribution_margin", (price - cost) / price * 100, "%", "(price - unit_variable_cost) / price * 100", a["basis"])
    if d >= m:
        out["risks"].append("The discount meets or exceeds the contribution margin: discounted units add no contribution.")
        out["findings"].append(finding("No volume increase can recover the lost contribution at this discount.", CALCULATED))
        return
    record(out, a, "required_volume_increase", d / (m - d) * 100, "%", "discount_pct / (contribution_margin - discount_pct) * 100", a["basis"])
    out["assumptions"].append("Variable cost per unit is unchanged by the discount and fixed costs are unaffected.")


def sensitivity(a: dict, out: dict, ctx: Any) -> None:
    cost, fixed = nonnegative(a["unit_variable_cost"], "Variable cost"), nonnegative(a["fixed_cost"], "Fixed cost")
    for point in a["price_points"]:
        price = nonnegative(point["price"], "Price point")
        label = f"price {display(price)}"
        unit_c = record(out, point, label + " / contribution_per_unit", price - cost, a["currency"], "price - unit_variable_cost", "hypothetical")
        if unit_c > 0:
            record(out, point, label + " / break_even_units", (fixed / unit_c).to_integral_value(rounding=ROUND_CEILING), "units per " + a["period"], "ceil(fixed_cost / contribution_per_unit)", "hypothetical")
        if "expected_units" in point:
            units, basis, refs = quant(out, point["expected_units"], f"Expected units at {label}")
            record(out, point, label + " / operating_profit", units * unit_c - fixed, a["currency"] + " per " + a["period"], "expected_units * contribution_per_unit - fixed_cost", basis, refs)
    if not any("expected_units" in p for p in a["price_points"]):
        out["limitations"].append("No volume estimates were supplied, so only break-even volumes are shown. TITAN does not assume a demand curve.")


def freemium(a: dict, out: dict, ctx: Any) -> None:
    users = Decimal(a["free_users"])
    conversion = percent(a["conversion_pct"], "Free-to-paid conversion") / 100
    price = nonnegative(a["price"], "Price")
    f, g = nonnegative(a["cost_per_free_user"], "Free-user cost"), nonnegative(a["cost_per_paid_user"], "Paid-user cost")
    paid = users * conversion
    unit = f"{a['currency']} per {a['period']}"
    revenue = record(out, a, "paid_revenue", paid * price, unit, "free_users * conversion * price", "hypothetical")
    cost = record(out, a, "serving_cost", users * (1 - conversion) * f + paid * g, unit, "users * (1 - conversion) * cost_per_free_user + users * conversion * cost_per_paid_user", "hypothetical")
    record(out, a, "net_contribution", revenue - cost, unit, "paid_revenue - serving_cost", "hypothetical")
    denominator = price - g + f
    if denominator <= 0:
        out["risks"].append("Each paid user costs at least as much as they pay: no conversion rate breaks even.")
    else:
        record(out, a, "break_even_conversion", f / denominator * 100, "%", "cost_per_free_user / (price - cost_per_paid_user + cost_per_free_user) * 100", "hypothetical")
    out["assumptions"].append("Conversion rate and per-user costs are assumptions; free users who never convert still consume support and infrastructure.")


def wtp_evidence(a: dict, out: dict, ctx: Any) -> None:
    groups: dict[str, list[Decimal]] = {}
    for e in a["entries"]:
        kind, label = STRENGTH[e["source"]]
        amount = nonnegative(e["amount"], "Willingness-to-pay amount")
        count = e.get("count", 1)
        out["findings"].append(finding(f"{e['source'].replace('_', ' ')}: {display(amount)} {e['currency']} ({e.get('period', 'unspecified period')}, n={count}) is {kind} evidence.", label))
        if kind == "behavioural":
            groups.setdefault(f"{e['currency']}|{e.get('period', 'one_time')}", []).extend([amount] * min(count, 1000))
    for key, values in groups.items():
        ccy, period = key.split("|")
        record(out, {"entries": a["entries"]}, f"median_paid_price_{period}", median(values), ccy, "median of paid or preordered amounts", "user_supplied")
    if not groups:
        out["findings"].append(finding("No behavioural evidence (payments or preorders) was supplied. Price remains unvalidated.", UNVERIFIED))
        out["limitations"].append("Stated willingness to pay usually overstates actual purchasing. Run a price test with real commitments.")


OPS = {
    "cost_plus": cost_plus,
    "value_based": value_based,
    "competitor_based": competitor_based,
    "tiered": tiered,
    "discount": discount,
    "sensitivity": sensitivity,
    "freemium": freemium,
    "wtp_evidence": wtp_evidence,
}


def run(args: dict, ctx: Any, prior: Any) -> dict:
    with localcontext(Context(prec=60)):
        out = base(INPUT, METHOD)
        a = {"basis": "user_supplied", **args}
        OPS[a["operation"]](a, out, ctx)
        out["limitations"].append("Pricing outputs are scenarios. An optimal price cannot be established without purchase evidence. Use ATLAS for full financial projections.")
        return out


OPT = {"basis": BASIS}
OBS = obj(
    {"name": NAME, "amount": NUM, "currency": CCY, "period": {"enum": ["one_time", *PERIOD["enum"]]}, "observed_on": DATE, "url": HTTPS},
    ["name", "amount", "currency", "period", "observed_on"],
)
SCHEMA = {
    "oneOf": [
        variant("cost_plus", {"currency": CCY, "unit_cost": NUM, "markup_pct": NUM}, OPT),
        variant(
            "value_based",
            {"currency": CCY, "reference_price": QUANT, "differentiation_value": QUANT, "capture_low_pct": NUM, "capture_high_pct": NUM},
        ),
        variant(
            "competitor_based",
            {"currency": CCY, "period": {"enum": ["one_time", *PERIOD["enum"]]}, "observations": arr(OBS, 30)},
            {"our_price": NUM},
        ),
        variant(
            "tiered",
            {"currency": CCY, "period": PERIOD, "tiers": arr(obj({"name": NAME, "price": NUM, "unit_cost": NUM, "mix_pct": NUM}, ["name", "price", "unit_cost"]), 8, 2)},
            OPT,
        ),
        variant("discount", {"price": NUM, "unit_variable_cost": NUM, "discount_pct": NUM}, OPT),
        variant(
            "sensitivity",
            {
                "currency": CCY,
                "period": PERIOD,
                "unit_variable_cost": NUM,
                "fixed_cost": NUM,
                "price_points": arr(obj({"price": NUM, "expected_units": QUANT}, ["price"]), 12),
            },
        ),
        variant(
            "freemium",
            {
                "currency": CCY,
                "period": PERIOD,
                "free_users": COUNT,
                "conversion_pct": NUM,
                "price": NUM,
                "cost_per_free_user": NUM,
                "cost_per_paid_user": NUM,
            },
        ),
        variant("wtp_evidence", {"entries": arr(WTP, 50)}),
    ]
}

TOOL = Tool(
    "pricing_scenario_calculator",
    "Cost-plus, value-based, competitor-based, tiered, discount, sensitivity, freemium and willingness-to-pay evidence analysis.",
    SCHEMA,
    run,
    category="calculation",
)

