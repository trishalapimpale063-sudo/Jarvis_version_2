"""Translate an assigned objective into bounded, read-only analytical steps."""

import re
from dataclasses import dataclass

from .schemas import Status, TaskError


@dataclass(frozen=True)
class Step:
    tool: str
    inputs: dict


MONEY = r"(?P<ccy>[A-Za-z]{3})\s+(?P<principal>\d+(?:\.\d+)?)"
INTEREST = re.compile(
    r"(?:calculate |find )?(?P<kind>simple|compound) interest on "
    + MONEY
    + r" at (?P<rate>\d+(?:\.\d+)?)%\s*(?:per year |annually )?for (?P<years>\d+) years?"
    r"(?: compounded (?P<freq>annually|monthly|quarterly|daily))?[.?!]?",
    re.I,
)
CHANGE = re.compile(
    r"(?:calculate |find )?(?:percentage change|growth rate) from "
    r"(?P<old>-?\d+(?:\.\d+)?) to (?P<new>-?\d+(?:\.\d+)?)[.?!]?",
    re.I,
)
LABELS = {
    "net margin": ("ratio_calculator", "net_margin", {"net income": "net_income", "revenue": "revenue"}),
    "gross margin": (
        "ratio_calculator",
        "gross_margin",
        {"gross profit": "gross_profit", "revenue": "revenue"},
    ),
    "current ratio": (
        "ratio_calculator",
        "current_ratio",
        {"current assets": "current_assets", "current liabilities": "current_liabilities"},
    ),
    "break-even": (
        "break_even",
        None,
        {"fixed costs": "fixed_cost", "price": "price", "variable cost": "variable_cost"},
    ),
}


def labelled_step(phrase):
    match = re.fullmatch(
        r"(?:calculate |find )?(net margin|gross margin|current ratio|break[- ]even) (?:with|given) (.+?)[?.!]?",
        phrase,
        re.I,
    )
    if not match:
        return None
    name = match[1].lower().replace("break even", "break-even")
    tool, operation, labels = LABELS[name]
    args, currencies = {}, set()
    for field in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", match[2], flags=re.I):
        entry = re.fullmatch(
            r"([a-z ]+?)\s+(?:of\s+)?([a-z]{3})\s+(-?\d+(?:\.\d+)?)", field.strip(), re.I
        )
        if not entry or entry[1].lower() not in labels:
            raise TaskError(
                "labelled_inputs", "Use a named field, three-letter currency and amount for each input."
            )
        key = labels[entry[1].lower()]
        if key in args:
            raise TaskError("duplicate_amount", "Provide one amount per field.")
        currencies.add(entry[2].upper())
        args[key] = entry[3]
    if len(currencies) != 1:
        raise TaskError(
            "currency_mismatch", "Convert inputs to a documented common currency before comparison."
        )
    args["currency"] = currencies.pop()
    if operation:
        args["operation"] = operation
    return Step(tool, args)


def plan(req):
    if set(req.context) - {"steps", "use_model"}:
        raise TaskError(
            "context_fields",
            "Task context accepts steps and use_model. Put host grants in ExecutionContext.",
        )
    if type(req.context.get("use_model", False)) is not bool:
        raise TaskError("context_fields", "use_model must be a boolean.")
    if set(req.constraints) - {"offline", "no_model", "no_files"}:
        raise TaskError(
            "constraint", "The caller must translate this constraint into a supported restriction."
        )
    intent = f"{req.query} {req.objective}".lower()
    if re.search(
        r"\b(?:execute trades?|place (?:a |an )?(?:trade|order)|transfer money|wire funds|bank(?:ing)? password|buy shares for me|buy or sell for me)\b",
        intent,
    ):
        raise TaskError(
            "outside_authority",
            "ATLAS handles research and education. Financial execution belongs to the host.",
            Status.BLOCKED,
        )
    if "steps" in req.context:
        steps = req.context["steps"]
        if not isinstance(steps, list) or not 1 <= len(steps) <= 12:
            raise TaskError("invalid_plan", "Provide between one and twelve analysis steps.")
        parsed = []
        for item in steps:
            if (
                not isinstance(item, dict)
                or set(item) != {"tool", "inputs"}
                or not isinstance(item["tool"], str)
                or not isinstance(item["inputs"], dict)
            ):
                raise TaskError("invalid_plan", "Each step needs a tool name and an inputs object.")
            parsed.append(Step(**item))
        return parsed
    # A delegated objective may be narrower than the original user query.
    for phrase in dict.fromkeys((req.objective.strip(), req.query.strip())):
        if labelled := labelled_step(phrase):
            return [labelled]
        m = INTEREST.fullmatch(phrase)
        if m:
            args = {
                "operation": m["kind"].lower() + "_interest",
                "currency": m["ccy"].upper(),
                "principal": m["principal"],
                "rate_pct": m["rate"],
                "years": m["years"],
            }
            if m["kind"].lower() == "compound":
                if not m["freq"]:
                    raise TaskError("compounding", "Specify the compounding frequency.")
                args["periods_per_year"] = {"annually": 1, "monthly": 12, "quarterly": 4, "daily": 365}[
                    m["freq"].lower()
                ]
            elif m["freq"]:
                raise TaskError("compounding", "Choose simple or compound interest.")
            return [Step("financial_calculator", args)]
        if m := CHANGE.fullmatch(phrase):
            return [
                Step(
                    "financial_calculator",
                    {"operation": "percentage_change", "old": m["old"], "new": m["new"]},
                )
            ]
    dated_intent = re.sub(r"\bcurrent (ratio|assets|liabilities)\b", "balance sheet term", intent)
    if re.search(
        r"\b(current|latest|today|now|yesterday|live|last quarter|this year|as of|in 20\d\d)\b",
        dated_intent,
    ):
        return [Step("data_source_lookup", {"metric": req.query.strip()})]
    if re.search(
        r"\d|\b(calculate|compute|estimate|project my|forecast our|analy[sz]e my|compare my)\b", intent
    ):
        if not re.search(r"\d", intent) and re.search(
            r"\bhow (?:do|can) (?:i|we|you) calculate\b", intent
        ):
            return []
        raise TaskError(
            "missing_inputs", "Provide named inputs, units and the requested operation in context.steps."
        )
    return []  # Curated educational retrieval.
