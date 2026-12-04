"""Result-bundle schemas, tool descriptors and finding helpers.

FINDING, SOURCE, CHECK, CALC, OUTPUT and the string/number primitives are identical to
ATLAS's ``tools/contracts.py`` (checked by tests/integration/test_contract.py). NEXT_STEP is
TITAN's provisional shape, also used by NEXUS. Every QUANTUM tool returns a BUNDLE: ATLAS's
OUTPUT plus internal ``next_steps`` that the agent merges into ``suggested_next_steps``.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from jsonschema import Draft202012Validator

from .schemas import AgentResult, Status, TaskError


def obj(props: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "object",
        "properties": props,
        "required": list(props) if required is None else required,
        "additionalProperties": False,
    }


def arr(items: dict, maximum: int = 50, minimum: int = 1) -> dict:
    return {"type": "array", "items": items, "minItems": minimum, "maxItems": maximum}


def enum(*values: str) -> dict:
    return {"enum": list(values)}


STR = {"type": "string", "minLength": 1, "maxLength": 240}
TEXT = {"type": "string", "minLength": 1, "maxLength": 20000}
NOTE = {"type": "string", "minLength": 1, "maxLength": 2000}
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

SPECIALISTS = ("atlas", "titan", "forge", "oracle", "nexus", "athena", "quantum", "muse", "sentinel", "chronos")
NEXT_STEP = {
    "oneOf": [
        obj({"type": {"const": "delegation_suggestion"}, "agent_id": enum(*SPECIALISTS), "objective": NOTE}),
        obj({"type": enum("clarification_question", "validation_experiment", "action_proposal"), "objective": NOTE}),
    ]
}
BUNDLE = obj({**OUTPUT["properties"], "next_steps": arr(NEXT_STEP, 60, 0)}, [])

# Shared QUANTUM input primitives.
ID = {"type": "string", "pattern": r"^[A-Za-z0-9][\w.:-]{0,63}$"}
COLUMN = {"type": "string", "minLength": 1, "maxLength": 200}
COLUMNS = arr(COLUMN, 500)
DATASET_REF = ID
SEED = {"type": "integer", "minimum": 0, "maximum": 2**31 - 1}
PROB = {"type": "number", "minimum": 0, "maximum": 1}


def check_schema(data: Any, schema: dict, output: bool = False) -> None:
    if not output and "oneOf" in schema and isinstance(data, dict) and "operation" in data:
        candidates = [s for s in schema["oneOf"] if s.get("properties", {}).get("operation", {}).get("const") == data["operation"]]
        if len(candidates) == 1:
            schema = candidates[0]
    error = next(Draft202012Validator(schema).iter_errors(data), None)
    if error:
        if output:
            raise TaskError("tool_output", "Tool output failed its schema.", Status.FAILED)
        path = ".".join(map(str, error.absolute_path)) or "inputs"
        if error.validator == "required":
            needed = ", ".join(k for k in error.validator_value if k not in error.instance)
            raise TaskError("missing_inputs", f"{path} requires {needed}.")
        if error.validator == "additionalProperties":
            raise TaskError("invalid_inputs", f"{path} has an unsupported field. {error.message[:200]}")
        raise TaskError("invalid_inputs", f"Check {path} against the tool schema ({error.validator}).")


@dataclass(frozen=True)
class Tool:
    """A typed, independently testable computation. ``run(inputs, state) -> bundle`` (sync or async)."""

    name: str
    purpose: str
    inputs: dict
    run: Callable[..., Any]
    methodology: str
    verification: str
    category: str = "analysis"
    permission: str | None = None
    limits: dict = field(default_factory=dict)
    timeout_s: float | None = None
    cancellation: str = "Checked before the tool starts and between internal stages; a stage already running finishes or is stopped by the task deadline."

    def describe(self) -> dict:
        from .registry import TOOL_TESTS

        return {
            "name": self.name,
            "purpose": self.purpose,
            "category": self.category,
            "input_schema": self.inputs,
            "output_schema": BUNDLE,
            "required_permissions": [self.permission] if self.permission else [],
            "methodology": self.methodology,
            "verification_method": self.verification,
            "resource_limits": self.limits,
            "timeout_seconds": self.timeout_s,
            "cancellation": self.cancellation,
            "failure_handling": "Structured TaskError (missing_inputs, invalid_inputs, missing_dataset, unknown_column, insufficient_data, resource_budget, resource_limit). A failed tool publishes no partial output.",
            "test_coverage": TOOL_TESTS[self.name],
        }


# Evidence labels prefixed to finding text. The finding schema is closed ({text, source_ids}),
# so the label lives in the text, as in TITAN and NEXUS.
LABEL = {
    "calculated": "[Calculated]",
    "statistical": "[Statistical evidence]",
    "correlation": "[Correlation, not causation]",
    "quality": "[Data quality]",
    "anomaly": "[Statistical anomaly]",
    "evaluation": "[Model evaluation]",
    "measured": "[Measured]",
    "proposed": "[Proposed, not executed]",
    "forecast": "[Forecast]",
    "synthetic": "[Synthetic data]",
    "assumption": "[Assumption]",
    "recommendation": "[Recommendation]",
    "analysis": "[Analysis]",
    "warning": "[Reliability warning]",
    "untrusted": "[Untrusted content]",
    "missing": "[Missing information]",
    "unverified": "[Unverified]",
}

METHOD = {
    "id": "quantum-method",
    "name": "QUANTUM deterministic computations (NumPy, pandas, SciPy, scikit-learn; methods in reports/STATISTICAL_VALIDATION.md)",
    "date": None,
    "url": None,
    "kind": "analytical_method",
    "limitation": "Computed exactly from the supplied data. The computation does not verify that the data are accurate, representative or causally interpretable.",
}
TASK_INPUT = {
    "id": "task-input",
    "name": "Task request and context supplied by the caller",
    "date": None,
    "url": None,
    "kind": "task_input",
    "limitation": "User- or orchestrator-supplied. QUANTUM did not independently verify it.",
}


def finding(label: str, text: str, sources: list[str]) -> dict:
    return {"text": f"{LABEL[label]} {text}".strip()[:20000], "source_ids": list(dict.fromkeys(sources))[:24] or ["task-input"]}


def check(name: str, status: str, detail: str) -> dict:
    return {"check": name[:240], "status": status, "detail": detail[:20000] or "-"}


def calc(name: str, value: Any, unit: str, formula: str, inputs: dict, basis: str, sources: list[str]) -> dict:
    return {
        "name": name[:240],
        "value": (fmt(value) if isinstance(value, float) else str(value))[:240] or "-",
        "unit": unit[:240] or "-",
        "formula": formula[:20000] or "-",
        "inputs": jsonable(inputs),
        "basis": basis,
        "source_ids": list(dict.fromkeys(sources))[:24] or ["task-input"],
    }


def step(kind: str, objective: str, agent: str | None = None) -> dict:
    if kind == "delegation_suggestion":
        return {"type": kind, "agent_id": agent, "objective": objective[:2000]}
    return {"type": kind, "objective": objective[:2000]}


def bundle(sources: list[dict] | None = None) -> dict:
    """Start a tool bundle with the standard method and input sources."""
    return {
        "findings": [],
        "calculations": [],
        "sources": [dict(s) for s in (sources if sources is not None else [METHOD, TASK_INPUT])],
        "verification": [],
        "risks": [],
        "limitations": [],
        "assumptions": [],
        "next_steps": [],
    }


def fmt(x: Any, digits: int = 6) -> str:
    """Render a number for display: significant digits, no exponent noise for ordinary values."""
    if x is None:
        return "n/a"
    if isinstance(x, bool):
        return str(x).lower()
    if isinstance(x, int):
        return str(x)
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    if math.isnan(v):
        return "n/a"
    if math.isinf(v):
        return "inf" if v > 0 else "-inf"
    if v == 0:
        return "0"
    if 1e-4 <= abs(v) < 1e12:
        s = f"{v:.{digits}g}"
        return s if "e" not in s else f"{v:.{digits}f}".rstrip("0").rstrip(".")
    return f"{v:.{max(digits - 2, 2)}e}"


def jsonable(value: Any, depth: int = 0) -> Any:
    """Convert numpy/pandas scalars and containers to strict JSON values (NaN/inf -> None)."""
    if depth > 12:
        return str(value)[:200]
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): jsonable(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [jsonable(v, depth + 1) for v in value]
    item = getattr(value, "item", None)  # numpy scalar
    if callable(item) and getattr(value, "ndim", 1) == 0:
        return jsonable(item(), depth + 1)
    tolist = getattr(value, "tolist", None)  # numpy array / pandas index
    if callable(tolist):
        return jsonable(tolist(), depth + 1)
    iso = getattr(value, "isoformat", None)  # datetime / Timestamp
    if callable(iso):
        try:
            return iso()
        except (TypeError, ValueError):
            return str(value)
    return str(value)[:500]


def merge(result: AgentResult, out: dict) -> None:
    """Merge a validated bundle into the result, de-duplicating sources and next steps."""
    check_schema(out, BUNDLE, output=True)
    known = {s["id"] for s in result.sources}
    for s in out.get("sources", []):
        if s["id"] not in known:
            result.sources.append(s)
            known.add(s["id"])
    result.findings.extend(out.get("findings", []))
    result.calculations.extend(out.get("calculations", []))
    result.verification.extend(out.get("verification", []))
    for key in ("risks", "limitations", "assumptions"):
        target = getattr(result, key)
        for item in out.get(key, []):
            if item not in target:
                target.append(item)
    seen = {(s["type"], s.get("agent_id"), s["objective"]) for s in result.suggested_next_steps}
    for s in out.get("next_steps", []):
        k = (s["type"], s.get("agent_id"), s["objective"])
        if k not in seen:
            result.suggested_next_steps.append(s)
            seen.add(k)
