"""Marketing and growth metrics with explicit definitions and denominators."""

from decimal import ROUND_CEILING, Decimal

from ..schemas import TaskError
from .common import (
    CALCULATED,
    base,
    check,
    deterministic,
    finding,
    nonnegative,
    percent,
    positive,
    ratio,
    record,
    rounded,
)
from .contracts import BASIS, CCY, COUNT, NUM, PERIOD, Tool, arr, enum, obj, variant

NAME = {"type": "string", "minLength": 1, "maxLength": 60}
Z_ALPHA = {"0.10": Decimal("1.644853627"), "0.05": Decimal("1.959963985"), "0.01": Decimal("2.575829304")}
Z_POWER = {"0.80": Decimal("0.841621234"), "0.90": Decimal("1.281551566"), "0.95": Decimal("1.644853627")}
DEFINITIONS = {
    "conversion_rate": "Conversion rate = conversions / eligible visitors (or leads) for the same step and period.",
    "cac": "Customer acquisition cost = total sales and marketing spend for acquisition / new customers acquired in the same period.",
    "ltv": "Simple lifetime value = average revenue per customer per period x gross margin / churn rate per period.",
    "ltv_cac": "LTV:CAC compares the gross-margin value of a customer with the cost of acquiring one.",
    "churn_rate": "Churn rate = customers lost during the period / customers at the start of the period.",
    "retention_rate": "Retention rate = (customers at end - new customers acquired) / customers at start.",
    "roas": "Return on advertising spend = revenue attributed to ads / ad spend. It measures revenue, not profit.",
    "funnel": "Step conversion = count at a stage / count at the previous stage.",
    "ab_test_sample_size": "Two-proportion sample size: n = (z_alpha/2 + z_beta)^2 x [p1(1-p1) + p2(1-p2)] / (p1 - p2)^2 per variant.",
    "channel_comparison": "Per channel: cost per lead = spend / leads; CAC = spend / customers.",
}


def conversion_rate(a: dict, out: dict) -> None:
    if a["conversions"] > a["visitors"]:
        raise TaskError("inconsistent_inputs", "Conversions cannot exceed the visitors or leads at the same step.")
    record(out, a, "conversion_rate", ratio(Decimal(a["conversions"]), Decimal(a["visitors"]), "visitor count") * 100, "%", "conversions / visitors * 100", a["basis"])


def cac(a: dict, out: dict) -> None:
    spend = nonnegative(a["acquisition_spend"], "Acquisition spend")
    record(out, a, "customer_acquisition_cost", ratio(spend, Decimal(a["new_customers"]), "new-customer count"), a["currency"] + "/customer", "acquisition_spend / new_customers", a["basis"])
    out["assumptions"].append("Spend and new customers cover the same period, and spend includes every acquisition cost you want counted (ads, sales time, tools).")


def ltv(a: dict, out: dict) -> None:
    arpu = nonnegative(a["arpu"], "Average revenue per customer")
    margin = percent(a["gross_margin_pct"], "Gross margin")
    churn = percent(a["churn_pct"], "Churn rate")
    if churn == 0:
        raise TaskError("churn_zero", "A zero churn rate implies infinite lifetime. Supply an observed churn rate or a finite lifetime.")
    lifetime = record(out, a, "expected_lifetime", 100 / churn, a["period"] + "s", "1 / (churn_pct / 100)", a["basis"])
    value = arpu * margin / 100 * lifetime
    record(out, a, "customer_lifetime_value", value, a["currency"], "arpu * gross_margin_pct / 100 / (churn_pct / 100)", a["basis"])
    out["assumptions"].append("Constant revenue, margin and churn per period; no discounting or expansion revenue.")
    if churn < 2 and a["period"] == "month":
        out["verification"].append(check("churn_realism", "qualified", "Monthly churn below 2% implies an average lifetime above four years. Confirm it with cohort data."))


def ltv_cac(a: dict, out: dict) -> None:
    value, cost = nonnegative(a["ltv"], "LTV"), positive(a["cac"], "CAC")
    r = record(out, a, "ltv_to_cac", value / cost, "times", "ltv / cac", a["basis"])
    if r < 1:
        out["risks"].append("Lifetime value is below acquisition cost: each new customer loses money on these inputs.")
    out["findings"].append(finding(f"LTV:CAC = {rounded(r)}. Ratios such as 3:1 are rules of thumb, not thresholds that guarantee viability.", CALCULATED))
    if "arpu" in a and "gross_margin_pct" in a:
        monthly_margin = nonnegative(a["arpu"]) * percent(a["gross_margin_pct"]) / 100
        record(out, a, "cac_payback", ratio(cost, monthly_margin, "gross margin per period"), a.get("period", "period") + "s", "cac / (arpu * gross_margin_pct / 100)", a["basis"])


def churn_rate(a: dict, out: dict) -> None:
    start = a["customers_start"]
    if a["customers_lost"] > start:
        raise TaskError("inconsistent_inputs", "Customers lost cannot exceed customers at the start of the period.")
    churn = record(out, a, "churn_rate", ratio(Decimal(a["customers_lost"]), Decimal(start), "starting customer count") * 100, "% per " + a["period"], "customers_lost / customers_start * 100", a["basis"])
    record(out, a, "retention_rate", 100 - churn, "% per " + a["period"], "100 - churn_rate", a["basis"])


def retention_rate(a: dict, out: dict) -> None:
    kept = a["customers_end"] - a["new_customers"]
    if kept < 0 or kept > a["customers_start"]:
        raise TaskError("inconsistent_inputs", "Customers retained must be between zero and the starting count. Check end and new-customer counts.")
    rate = record(out, a, "retention_rate", ratio(Decimal(kept), Decimal(a["customers_start"]), "starting customer count") * 100, "% per " + a["period"], "(customers_end - new_customers) / customers_start * 100", a["basis"])
    record(out, a, "churn_rate", 100 - rate, "% per " + a["period"], "100 - retention_rate", a["basis"])


def roas(a: dict, out: dict) -> None:
    revenue, spend = nonnegative(a["attributed_revenue"], "Attributed revenue"), positive(a["ad_spend"], "Ad spend")
    value = record(out, a, "roas", revenue / spend, "times", "attributed_revenue / ad_spend", a["basis"])
    if "gross_margin_pct" in a:
        margin = percent(a["gross_margin_pct"], "Gross margin")
        if margin == 0:
            raise TaskError("denominator", "Gross margin must be above zero to compute break-even ROAS.")
        breakeven = record(out, a, "break_even_roas", 100 / margin, "times", "1 / (gross_margin_pct / 100)", a["basis"])
        if value < breakeven:
            out["risks"].append("ROAS is below the break-even level for the stated gross margin: the ads lose money before overheads.")
    out["assumptions"].append("Revenue attribution to ads is taken as supplied. Attribution windows and models change ROAS materially.")


def funnel(a: dict, out: dict) -> None:
    stages = a["stages"]
    for prev, cur in zip(stages, stages[1:], strict=False):
        if cur["count"] > prev["count"]:
            out["verification"].append(check("funnel_monotonic", "failed", f"{cur['name']} has more entries than {prev['name']}. Stages may use different periods or definitions."))
            continue
        record(out, {"from": prev, "to": cur}, f"{prev['name']} -> {cur['name']}", ratio(Decimal(cur["count"]), Decimal(prev["count"]), prev["name"] + " count") * 100, "%", "count_to / count_from * 100", a["basis"])
    record(out, a, "overall_conversion", ratio(Decimal(stages[-1]["count"]), Decimal(stages[0]["count"]), "first-stage count") * 100, "%", "last_stage / first_stage * 100", a["basis"])
    steps = [c for c in out["calculations"] if "->" in c["name"]]
    if steps:
        weakest = min(steps, key=lambda c: Decimal(c["value"]))
        out["findings"].append(finding(f"The lowest step conversion is {weakest['name']} at {rounded(Decimal(weakest['value']))}%. Investigate it before adding traffic.", CALCULATED))


def ab_test_sample_size(a: dict, out: dict) -> None:
    p1 = percent(a["baseline_rate_pct"], "Baseline rate") / 100
    effect = positive(a["minimum_detectable_effect"], "Minimum detectable effect")
    p2 = p1 + effect / 100 if a["effect_type"] == "absolute_points" else p1 * (1 + effect / 100)
    if not 0 < p1 < 1 or not 0 < p2 < 1:
        raise TaskError("rate_range", "Baseline and target rates must both lie strictly between 0% and 100%.")
    z = Z_ALPHA[a["alpha"]] + Z_POWER[a["power"]]
    n = (z * z * (p1 * (1 - p1) + p2 * (1 - p2)) / ((p1 - p2) ** 2)).to_integral_value(rounding=ROUND_CEILING)
    record(out, a, "sample_size_per_variant", n, "visitors", DEFINITIONS["ab_test_sample_size"], "hypothetical")
    record(out, a, "target_rate", p2 * 100, "%", "baseline adjusted by the minimum detectable effect", "hypothetical")
    out["assumptions"].append(f"Two-sided test at alpha {a['alpha']} with power {a['power']}; independent visitors; fixed sample size decided before the test.")
    if "weekly_visitors" in a:
        weekly = positive(a["weekly_visitors"], "Weekly visitors")
        record(out, a, "test_duration", (2 * n / weekly).to_integral_value(rounding=ROUND_CEILING), "weeks", "ceil(2 * sample_size_per_variant / weekly_visitors)", "hypothetical")


def channel_comparison(a: dict, out: dict) -> None:
    rows = []
    for c in a["channels"]:
        spend = nonnegative(c["spend"], "Channel spend")
        if c["customers"] > c["leads"]:
            raise TaskError("inconsistent_inputs", f"{c['name']} has more customers than leads.")
        inputs = dict(c, currency=a["currency"])
        if c["leads"]:
            record(out, inputs, c["name"] + " / cost_per_lead", spend / c["leads"], a["currency"] + "/lead", "spend / leads", a["basis"])
        if c["customers"]:
            rows.append((spend / c["customers"], c["name"]))
            record(out, inputs, c["name"] + " / cac", rows[-1][0], a["currency"] + "/customer", "spend / customers", a["basis"])
            if c["customers"] < 10:
                out["verification"].append(check("sample_size", "qualified", f"{c['name']} has fewer than 10 customers. Its CAC is unstable."))
        else:
            out["findings"].append(finding(f"{c['name']} produced no customers in the supplied period, so CAC is undefined.", CALCULATED))
    if rows:
        best = min(rows)
        out["findings"].append(finding(f"Lowest observed CAC: {best[1]} at {rounded(best[0])} {a['currency']} per customer, on the supplied data.", CALCULATED))
    out["limitations"].append("Channel CAC uses last-touch counts as supplied. Customer quality and retention may differ by channel.")


OPS = {
    "conversion_rate": conversion_rate,
    "cac": cac,
    "ltv": ltv,
    "ltv_cac": ltv_cac,
    "churn_rate": churn_rate,
    "retention_rate": retention_rate,
    "roas": roas,
    "funnel": funnel,
    "ab_test_sample_size": ab_test_sample_size,
    "channel_comparison": channel_comparison,
}


def run(args: dict) -> dict:
    out = base()
    a = {"basis": "user_supplied", **args}
    OPS[a["operation"]](a, out)
    out["assumptions"].insert(0, "Definition: " + DEFINITIONS[a["operation"]])
    if a["operation"] in {"conversion_rate", "cac", "ltv", "churn_rate", "retention_rate", "roas"}:
        main = next(c for c in out["calculations"] if c["name"] in {"conversion_rate", "customer_acquisition_cost", "customer_lifetime_value", "churn_rate", "retention_rate", "roas"})
        out["findings"].append(finding(f"{main['name'].replace('_', ' ')} = {rounded(Decimal(main['value']))} {main['unit']}.", CALCULATED))
    return out


OPT = {"basis": BASIS}
POS_COUNT = {"type": "integer", "minimum": 1, "maximum": 10**12}
SCHEMA = {
    "oneOf": [
        variant("conversion_rate", {"conversions": COUNT, "visitors": POS_COUNT}, OPT),
        variant("cac", {"currency": CCY, "acquisition_spend": NUM, "new_customers": POS_COUNT}, OPT),
        variant("ltv", {"currency": CCY, "period": PERIOD, "arpu": NUM, "gross_margin_pct": NUM, "churn_pct": NUM}, OPT),
        variant("ltv_cac", {"currency": CCY, "ltv": NUM, "cac": NUM}, {**OPT, "arpu": NUM, "gross_margin_pct": NUM, "period": PERIOD}),
        variant("churn_rate", {"period": PERIOD, "customers_start": POS_COUNT, "customers_lost": COUNT}, OPT),
        variant("retention_rate", {"period": PERIOD, "customers_start": POS_COUNT, "customers_end": COUNT, "new_customers": COUNT}, OPT),
        variant("roas", {"currency": CCY, "attributed_revenue": NUM, "ad_spend": NUM}, {**OPT, "gross_margin_pct": NUM}),
        variant("funnel", {"stages": arr(obj({"name": NAME, "count": COUNT}), 12, 2)}, OPT),
        variant(
            "ab_test_sample_size",
            {
                "baseline_rate_pct": NUM,
                "minimum_detectable_effect": NUM,
                "effect_type": enum("absolute_points", "relative_pct"),
                "alpha": enum(*Z_ALPHA),
                "power": enum(*Z_POWER),
            },
            {**OPT, "weekly_visitors": NUM},
        ),
        variant(
            "channel_comparison",
            {"currency": CCY, "channels": arr(obj({"name": NAME, "spend": NUM, "leads": COUNT, "customers": COUNT}), 12)},
            OPT,
        ),
    ]
}

TOOL = Tool(
    "marketing_metric_calculator",
    "Conversion, CAC, LTV, LTV:CAC, churn, retention, ROAS, funnels, A/B sample size and channel comparison.",
    SCHEMA,
    deterministic(run),
    category="calculation",
)

