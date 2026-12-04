"""Bounded JSON schemas shared by discovery, execution and evaluation."""

from jsonschema import Draft202012Validator

from .schemas import Status, TaskError


def obj(props, required=None):
    return {
        "type": "object",
        "properties": props,
        "required": list(props) if required is None else required,
        "additionalProperties": False,
    }


def arr(items, maximum=50, minimum=1):
    return {"type": "array", "items": items, "minItems": minimum, "maxItems": maximum}


def enum(*values):
    return {"enum": list(values)}


STR = {"type": "string", "minLength": 1, "maxLength": 240}
TEXT = {"type": "string", "minLength": 1, "maxLength": 20000}
NUM = {
    "oneOf": [
        {"type": "number", "minimum": -(10**18), "maximum": 10**18},
        {"type": "string", "pattern": r"^-?(?:0|[1-9]\d{0,17})(?:\.\d{1,12})?$", "maxLength": 32},
    ]
}
CCY = enum("USD", "INR", "GBP", "EUR", "CAD", "AUD", "CHF", "JPY", "CNY", "NZD", "BRL", "ZAR", "SGD", "AED")
BASIS = enum("user_supplied", "actual", "hypothetical")
FINDING = obj({"text": TEXT, "source_ids": arr(STR, 24)})
SOURCE = obj(
    {
        "id": STR,
        "name": TEXT,
        "date": {"type": ["string", "null"]},
        "url": {"type": ["string", "null"]},
        "kind": STR,
        "limitation": TEXT,
    }
)
CHECK = obj({"check": STR, "status": enum("passed", "qualified", "failed"), "detail": TEXT})
CALC = obj(
    {
        "name": STR,
        "value": STR,
        "unit": STR,
        "formula": TEXT,
        "inputs": {"type": "object"},
        "basis": BASIS,
        "source_ids": arr(STR, 24),
    }
)
OUTPUT = obj(
    {
        "findings": arr(FINDING, 120, 0),
        "calculations": arr(CALC, 250, 0),
        "sources": arr(SOURCE, 100, 0),
        "verification": arr(CHECK, 120, 0),
        "risks": arr(TEXT, 100, 0),
        "limitations": arr(TEXT, 100, 0),
        "assumptions": arr(TEXT, 100, 0),
    },
    [],
)


def check_schema(data, schema, output=False):
    if not output and "oneOf" in schema and isinstance(data, dict) and "operation" in data:
        candidates = [
            s
            for s in schema["oneOf"]
            if s.get("properties", {}).get("operation", {}).get("const") == data["operation"]
        ]
        if len(candidates) == 1:
            schema = candidates[0]
    error = next(Draft202012Validator(schema).iter_errors(data), None)
    if error:
        if output:
            raise TaskError("tool_output", "Tool output failed its schema.", Status.FAILED)
        field = ".".join(map(str, error.absolute_path)) or "inputs"
        if error.validator == "required":
            needed = ", ".join(k for k in error.validator_value if k not in error.instance)
            raise TaskError("missing_inputs", f"{field} requires {needed}.")
        raise TaskError("invalid_inputs", f"Check {field} against the tool schema ({error.validator}).")
