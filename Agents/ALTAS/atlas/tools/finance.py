"""Single-currency calculations. All arithmetic runs inside an explicit decimal context."""

from decimal import ROUND_CEILING, Context, Decimal, localcontext

from ..schemas import TaskError
from .contracts import BASIS, CCY, NUM, STR, Tool, arr, enum, obj

INPUT = {
    "id": "task-input",
    "name": "Caller-supplied analytical inputs",
    "date": None,
    "url": None,
    "kind": "task_input",
    "limitation": "Input values and labels have not been independently audited.",
}


def number(value):
    n = Decimal(str(value))
    if not n.is_finite() or abs(n) > 10**18 or n.as_tuple().exponent < -12:
        raise TaskError(
            "range", "Use finite decimal amounts up to 18 digits with at most 12 decimal places."
        )
    return n


def nonnegative(value):
    n = number(value)
    if n < 0:
        raise TaskError("negative_input", "This quantity requires a nonnegative value.")
    return n


def display(n):
    s = format(n, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def ratio(a, b):
    if b <= 0:
        raise TaskError("denominator", "A positive denominator is required for a meaningful comparison.")
    return a / b


def finding(text, refs=("task-input",)):
    return {"text": text, "source_ids": list(refs)}


def check(name, status, detail):
    return {"check": name, "status": status, "detail": detail}


def base():
    return {
        "sources": [INPUT.copy()],
        "findings": [],
        "calculations": [],
        "risks": [],
        "assumptions": [],
        "verification": [],
        "limitations": [],
    }


def record(out, args, name, value, unit, formula, basis=None):
    if not value.is_finite() or value.adjusted() > 40:
        raise TaskError("result_range", "Result exceeds the supported analysis range.")
    out["calculations"].append(
        {
            "name": name,
            "value": display(value),
            "unit": unit,
            "formula": formula,
            "inputs": args,
            "basis": basis or args.get("basis", "user_supplied"),
            "source_ids": ["task-input"],
        }
    )


def variant(op, fields, optional=None, money=True):
    props = {"operation": {"const": op}, **({"currency": CCY} if money else {}), **fields}
    return obj({**props, "basis": BASIS, **(optional or {})}, list(props))


def alternatives(*schemas):
    return {"oneOf": list(schemas)}


def financial(inputs):
    output = base()
    operation = inputs["operation"]
    if operation in {"simple_interest", "compound_interest"}:
        principal, rate, years = (nonnegative(inputs[k]) for k in ("principal", "rate_pct", "years"))
        if years > 150 or rate > 100:
            raise TaskError(
                "assumption_range",
                "Review the horizon (up to 150 years) or annual rate (up to 100 percent).",
            )
        if operation == "simple_interest":
            ending_balance = principal + principal * rate * years / 100
            formula = "principal * (1 + rate_pct / 100 * years)"
        else:
            frequency = number(inputs["periods_per_year"])
            if years * frequency != (years * frequency).to_integral_value():
                raise TaskError("periods", "Supply a whole number of compounding periods.")
            ending_balance = principal * (1 + rate / (100 * frequency)) ** int(years * frequency)
            formula = (
                "principal * (1 + rate_pct / (100 * periods_per_year)) ^ (years * periods_per_year)"
            )
        record(
            output, inputs, "ending_balance", ending_balance, inputs["currency"], formula, "hypothetical"
        )
        record(
            output,
            inputs,
            "interest_earned",
            ending_balance - principal,
            inputs["currency"],
            "ending_balance - principal",
            "hypothetical",
        )
        output["assumptions"].append(
            "Constant annual rate, no deposits, fees, taxes or intermediate rounding."
        )
    elif operation in {"growth_rate", "percentage_change"}:
        old, new = number(inputs["old"]), number(inputs["new"])
        record(output, inputs, operation, ratio(new - old, old) * 100, "%", "(new - old) / old * 100")
        output["assumptions"].append(
            "The two observations use the same unit, definition and interval basis."
        )
    else:
        receipts, payments = nonnegative(inputs["inflows"]), nonnegative(inputs["outflows"])
        net = receipts - payments
        record(output, inputs, "net_cash_flow", net, inputs["currency"], "inflows - outflows")
        record(
            output,
            inputs,
            "ending_cash",
            number(inputs["opening_cash"]) + net,
            inputs["currency"],
            "opening_cash + net_cash_flow",
        )
    return output


RATIOS = {
    "net_margin": ("net_income", "revenue", "%"),
    "gross_margin": ("gross_profit", "revenue", "%"),
    "current_ratio": ("current_assets", "current_liabilities", "times"),
    "liabilities_to_equity": ("liabilities", "equity", "times"),
}


def ratios(inputs):
    output = base()
    numerator_field, denominator_field, unit = RATIOS[inputs["operation"]]
    numerator = (
        number(inputs[numerator_field])
        if numerator_field in {"net_income", "gross_profit"}
        else nonnegative(inputs[numerator_field])
    )
    scale = 100 if unit == "%" else 1
    record(
        output,
        inputs,
        inputs["operation"],
        ratio(numerator, number(inputs[denominator_field])) * scale,
        unit,
        f"{numerator_field} / {denominator_field}" + (" * 100" if scale == 100 else ""),
    )
    return output


def break_even(inputs):
    output = base()
    price, variable, fixed = (nonnegative(inputs[k]) for k in ("price", "variable_cost", "fixed_cost"))
    contribution = price - variable
    record(
        output,
        inputs,
        "contribution_per_unit",
        contribution,
        inputs["currency"] + "/unit",
        "price - variable_cost",
        "hypothetical",
    )
    if contribution <= 0:
        output["risks"].append("An additional unit contributes zero or less toward fixed costs.")
        output["findings"].append(
            finding(
                "No positive sales volume can cover positive fixed costs."
                if fixed
                else "At zero volume the business breaks even. Additional sales cannot increase profit."
            )
        )
    else:
        units = (fixed / contribution).to_integral_value(rounding=ROUND_CEILING)
        record(
            output,
            inputs,
            "break_even_units",
            units,
            "units",
            "ceil(fixed_cost / contribution_per_unit)",
            "hypothetical",
        )
        if not (units * contribution >= fixed and (units == 0 or (units - 1) * contribution < fixed)):
            raise TaskError(
                "rounding", "Precision was insufficient to validate the break-even threshold."
            )
        output["verification"].append(
            check(
                "whole_unit_threshold",
                "passed",
                "This volume covers fixed costs. One fewer positive-volume sale falls short.",
            )
        )
    output["assumptions"].append(
        "Single product, whole units, constant unit price and costs over the specified period."
    )
    return output


def statements(inputs):
    output = base()
    currency, operation = inputs["currency"], inputs["operation"]
    if operation == "balance_sheet":
        assets, liabilities = nonnegative(inputs["assets"]), nonnegative(inputs["liabilities"])
        equity = number(inputs["equity"])
        difference = assets - liabilities - equity
        record(
            output, inputs, "balance_difference", difference, currency, "assets - liabilities - equity"
        )
        output["verification"].append(
            check(
                "accounting_identity",
                "failed" if difference else "passed",
                "The balance sheet does not reconcile."
                if difference
                else "Assets equal liabilities plus equity.",
            )
        )
        if equity < 0:
            output["risks"].append("Reported liabilities exceed assets.")
    elif operation == "income_statement":
        revenue, expenses = number(inputs["revenue"]), nonnegative(inputs["total_expenses"])
        net = revenue - expenses
        record(output, inputs, "net_income", net, currency, "revenue - total_expenses")
        if revenue > 0:
            record(output, inputs, "net_margin", net / revenue * 100, "%", "net_income / revenue * 100")
        if "reported_net_income" in inputs:
            reconciles = number(inputs["reported_net_income"]) == net
            output["verification"].append(
                check(
                    "income_reconciliation",
                    "passed" if reconciles else "failed",
                    "Calculated and reported net income agree."
                    if reconciles
                    else "Calculated and reported net income differ.",
                )
            )
        output["assumptions"].append(
            "Revenue includes all income and total expenses include interest and taxes for the same period."
        )
    else:
        flows = [number(inputs[k]) for k in ("operating", "investing", "financing", "fx_effect")]
        ending = number(inputs["opening_cash"]) + sum(flows)
        record(
            output,
            inputs,
            "ending_cash",
            ending,
            currency,
            "opening_cash + operating + investing + financing + fx_effect",
        )
        if flows[0] < 0:
            output["risks"].append("Operating activities consumed cash in this period.")
        if "reported_ending_cash" in inputs:
            reconciles = ending == number(inputs["reported_ending_cash"])
            output["verification"].append(
                check(
                    "cash_reconciliation",
                    "passed" if reconciles else "failed",
                    "Ending cash reconciles."
                    if reconciles
                    else "Calculated and reported ending cash differ.",
                )
            )
    return output


def line_total(items):
    return sum((nonnegative(i["amount"]) for i in items), Decimal(0))


def budget(inputs):
    output = base()
    income, costs = line_total(inputs["income"]), line_total(inputs["expenses"])
    for key, amount, formula in [
        ("total_income", income, "sum(income amounts)"),
        ("total_expenses", costs, "sum(expense amounts)"),
        ("budget_surplus", income - costs, "total_income - total_expenses"),
    ]:
        record(output, inputs, key, amount, inputs["currency"], formula)
    if costs > income:
        output["risks"].append("Planned or reported expenses exceed income for the supplied period.")
    return output


def scenarios(inputs):
    output = base()
    names, profits = set(), []
    for scenario in inputs["scenarios"]:
        name = scenario["name"]
        if name in names:
            raise TaskError("scenario_names", "Give each scenario a distinct name.")
        names.add(name)
        units = number(scenario["units"])
        price, variable, fixed, opening = (
            nonnegative(scenario[k]) for k in ("price", "variable_cost", "fixed_cost", "opening_cash")
        )
        startup = line_total(scenario["startup_costs"])
        revenue = units * price
        profit = revenue - units * variable - fixed
        cash = opening - startup + profit * scenario["periods"]
        profits.append(profit)
        scenario_inputs = dict(scenario, currency=inputs["currency"], period=inputs["period"])
        for key, amount, formula in [
            ("startup_cost", startup, "sum(startup_costs)"),
            ("revenue_per_period", revenue, "units * price"),
            (
                "operating_cost_per_period",
                units * variable + fixed,
                "units * variable_cost + fixed_cost",
            ),
            ("operating_profit_per_period", profit, "units * (price - variable_cost) - fixed_cost"),
            ("ending_cash", cash, "opening_cash - startup_cost + operating_profit_per_period * periods"),
        ]:
            record(
                output,
                scenario_inputs,
                name + " / " + key,
                amount,
                inputs["currency"],
                formula,
                "hypothetical",
            )
        if min(opening - startup, cash) < 0:
            output["risks"].append(
                f"{name} has a funding shortfall at startup or by the end of the projection."
            )
    if len(profits) > 1:
        record(
            output,
            inputs,
            "operating_profit_spread",
            max(profits) - min(profits),
            inputs["currency"],
            "highest minus lowest operating profit per period",
            "hypothetical",
        )
    output["assumptions"].append(
        "Each period repeats the supplied volume and costs. All sales and expenses settle in cash in that period. Startup costs are paid before operations."
    )
    output["limitations"].append(
        "Demand, funding availability, working capital timing, tax and financing costs require separate evidence."
    )
    return output


def deterministic(fn):
    def wrapped(args, ctx, prior):
        with localcontext(Context(prec=60)):
            return fn(args)

    return wrapped


LINES = arr(obj({"name": STR, "amount": NUM}), 64, 0)
PRICE = {"price": NUM, "variable_cost": NUM, "fixed_cost": NUM}
PERIOD = enum("day", "week", "month", "quarter", "year")
INTEREST = {"principal": NUM, "rate_pct": NUM, "years": NUM}
SCENARIO = obj(
    {
        **PRICE,
        "name": {"type": "string", "minLength": 1, "maxLength": 60},
        "units": {"type": "integer", "minimum": 0, "maximum": 10**12},
        "opening_cash": NUM,
        "startup_costs": LINES,
        "periods": {"type": "integer", "minimum": 1, "maximum": 600},
    }
)
TOOLS = [
    Tool(
        "financial_calculator",
        "Calculate interest, growth, percentage change or cash flow.",
        alternatives(
            variant("simple_interest", INTEREST),
            variant(
                "compound_interest",
                {**INTEREST, "periods_per_year": {"type": "integer", "minimum": 1, "maximum": 366}},
            ),
            *[
                variant(op, {"old": NUM, "new": NUM}, money=False)
                for op in ("percentage_change", "growth_rate")
            ],
            variant("cash_flow", {"opening_cash": NUM, "inflows": NUM, "outflows": NUM}),
        ),
        deterministic(financial),
    ),
    Tool(
        "ratio_calculator",
        "Compare like-currency statement quantities.",
        alternatives(*[variant(op, {top: NUM, bottom: NUM}) for op, (top, bottom, _) in RATIOS.items()]),
        deterministic(ratios),
    ),
    Tool(
        "break_even",
        "Find the minimum whole-unit sales volume.",
        obj({"currency": CCY, **PRICE}),
        deterministic(break_even),
    ),
    Tool(
        "statement_analyzer",
        "Reconcile same-period financial statements.",
        alternatives(
            variant("balance_sheet", {k: NUM for k in ("assets", "liabilities", "equity")}),
            variant(
                "income_statement", {"revenue": NUM, "total_expenses": NUM}, {"reported_net_income": NUM}
            ),
            variant(
                "cash_flow_statement",
                {k: NUM for k in ("opening_cash", "operating", "investing", "financing", "fx_effect")},
                {"reported_ending_cash": NUM},
            ),
        ),
        deterministic(statements),
    ),
    Tool(
        "scenario_comparison",
        "Estimate startup cash, operating results and funding gaps across scenarios.",
        obj({"currency": CCY, "period": PERIOD, "scenarios": arr(SCENARIO, 8)}),
        deterministic(scenarios),
    ),
    Tool(
        "budget_analyzer",
        "Summarize income and expenses for one period.",
        obj({"currency": CCY, "period": PERIOD, "income": LINES, "expenses": LINES, "basis": BASIS}),
        deterministic(budget),
    ),
]
