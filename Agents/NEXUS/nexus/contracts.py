"""Result-bundle schemas, tool descriptors and finding helpers.

FINDING, SOURCE, CHECK, CALC, OUTPUT and the string/number primitives are identical to
ATLAS's ``tools/contracts.py`` (checked by tests/test_contract.py). NEXT_STEP is TITAN's
provisional shape. Every NEXUS tool returns a BUNDLE: ATLAS's OUTPUT plus internal
``next_steps`` that the agent merges into ``suggested_next_steps``.
"""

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

# Shared NEXUS input primitives.
ID = {"type": "string", "pattern": r"^[A-Za-z0-9][\w.:-]{0,63}$"}
LEVEL = enum("low", "medium", "high", "critical")
UNCERTAINTY = enum("low", "medium", "high")
DIRECTION = enum("benefit", "cost")
OBJECTIVE = enum("maximize", "minimize")
PROB_BASIS = enum("user_supplied", "estimated", "illustrative")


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
            raise TaskError("invalid_inputs", f"{path} has an unsupported field. {error.message}")
        raise TaskError("invalid_inputs", f"Check {path} against the tool schema ({error.validator}).")


def variant(op: str, fields: dict, optional: dict | None = None) -> dict:
    props = {"operation": {"const": op}, **fields}
    return obj({**props, **(optional or {})}, list(props))


@dataclass(frozen=True)
class Tool:
    name: str
    purpose: str
    inputs: dict
    run: Callable[[dict], dict]
    methodology: str
    category: str = "decision"
    permission: str | None = None
    limits: dict = field(default_factory=dict)

    def operations(self) -> list[str]:
        return [s["properties"]["operation"]["const"] for s in self.inputs.get("oneOf", []) if "operation" in s.get("properties", {})]

    def describe(self) -> dict:
        from .registry import TOOL_TESTS

        return {
            "name": self.name,
            "purpose": self.purpose,
            "category": self.category,
            "operations": self.operations(),
            "input_schema": self.inputs,
            "output_schema": BUNDLE,
            "required_permissions": [self.permission] if self.permission else [],
            "methodology": self.methodology,
            "resource_limits": self.limits,
            "failure_handling": "Structured TaskError (missing_inputs, invalid_inputs, invalid_probability, invalid_denominator, unit_mismatch, cycle). A failed step publishes no output.",
            "test_coverage": TOOL_TESTS[self.name],
        }


# Evidence-status labels prefixed to finding text. The finding schema is closed
# ({text, source_ids}), so the label lives in the text, as in TITAN.
LABEL = {
    "supported": "[Supported]",
    "partial": "[Partially supported]",
    "assumption": "[Assumption]",
    "unverified": "[Unverified]",
    "contradicted": "[Contradicted]",
    "recommendation": "[Recommendation]",
    "missing": "[Missing information]",
    "calculated": "[Calculated]",
    "hypothesis": "[Hypothesis]",
    "issue": "[Reasoning issue]",
    "conflict": "[Unresolved conflict]",
    "analysis": "[Analysis]",
    "review": "[Review]",
}

METHOD = {
    "id": "nexus-method",
    "name": "NEXUS deterministic analytical methods (reports/DECISION_METHODS.md)",
    "date": None,
    "url": None,
    "kind": "analytical_method",
    "limitation": "Computed exactly from the supplied inputs. The method does not verify that the inputs are true.",
}
TASK_INPUT = {
    "id": "task-input",
    "name": "Task request and context supplied by the caller",
    "date": None,
    "url": None,
    "kind": "task_input",
    "limitation": "User- or orchestrator-supplied. NEXUS did not independently verify it.",
}
PATTERN = {
    "id": "nexus-patterns",
    "name": "NEXUS pattern library (curated heuristics for hidden assumptions, reasoning weaknesses and consequences)",
    "date": None,
    "url": None,
    "kind": "heuristic",
    "limitation": "Pattern matches indicate questions worth checking, not established facts about this case.",
}


def finding(label: str, text: str, sources: list[str]) -> dict:
    return {"text": f"{LABEL[label]} {text}".strip()[:20000], "source_ids": list(dict.fromkeys(sources))[:24] or ["task-input"]}


def check(name: str, status: str, detail: str) -> dict:
    return {"check": name[:240], "status": status, "detail": detail[:20000] or "-"}


def calc(name: str, value: str, unit: str, formula: str, inputs: dict, basis: str, sources: list[str]) -> dict:
    return {
        "name": name[:240],
        "value": str(value)[:240],
        "unit": unit[:240] or "-",
        "formula": formula[:20000],
        "inputs": inputs,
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
