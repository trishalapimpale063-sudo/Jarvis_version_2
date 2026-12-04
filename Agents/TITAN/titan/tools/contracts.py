"""Bounded JSON schemas shared by discovery, execution and evaluation.

FINDING, SOURCE, CHECK, CALC and OUTPUT are identical to ATLAS's result-bundle
contracts (checked by tests/test_contract_atlas.py). Business-specific input
schemas build on the same primitives.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from jsonschema import Draft202012Validator

from ..schemas import Status, TaskError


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
COUNT = {"type": "integer", "minimum": 0, "maximum": 10**12}
DATE = {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"}
HTTPS = {"type": "string", "pattern": r"^https://[^\s@]+$", "maxLength": 500}
CCY = enum(
    "USD", "INR", "GBP", "EUR", "CAD", "AUD", "CHF", "JPY", "CNY", "NZD", "BRL", "ZAR", "SGD", "AED"
)
BASIS = enum("user_supplied", "actual", "hypothetical")
PERIOD = enum("day", "week", "month", "quarter", "year")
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
# TITAN tool bundles: ATLAS's OUTPUT plus suggested next steps (merged into suggested_next_steps).
BUNDLE = obj({**OUTPUT["properties"], "next_steps": arr(NEXT_STEP, 60, 0)}, [])

# A quantity whose provenance the caller must declare. "cited" requires a citation.
QUANT = obj(
    {
        "value": NUM,
        "basis": enum("cited", "user_assumption", "illustrative"),
        "citation": obj({"name": STR, "url": HTTPS, "date": DATE}, ["name"]),
    },
    ["value", "basis"],
)
EVIDENCE_TYPES = (
    "paying_customers",
    "preorders",
    "letters_of_intent",
    "interviews",
    "survey",
    "usability_tests",
    "waitlist",
    "search_data",
    "social_media",
    "anecdotal",
)
DEMAND = obj(
    {"type": enum(*EVIDENCE_TYPES), "count": COUNT, "description": NOTE},
    ["type", "description"],
)
WTP = obj(
    {
        "amount": NUM,
        "currency": CCY,
        "period": enum("one_time", *PERIOD["enum"]),
        "source": enum("paid", "preorder", "stated_in_interview", "survey", "competitor_price", "guess"),
        "count": COUNT,
    },
    ["amount", "currency", "source"],
)
RESOURCES = obj(
    {
        "budget": NUM,
        "currency": CCY,
        "hours_per_week": {"type": "number", "minimum": 0, "maximum": 168},
        "months": {"type": "integer", "minimum": 1, "maximum": 120},
        "team_size": {"type": "integer", "minimum": 1, "maximum": 10000},
        "skills": arr(STR, 30, 0),
    },
    [],
)
LINES = arr(obj({"name": STR, "amount": NUM}), 64, 0)
BRIEF = obj(
    {
        "idea": NOTE,
        "problem": NOTE,
        "target_customer": NOTE,
        "solution": NOTE,
        "existing_alternatives": arr(STR, 30, 0),
        "differentiation": NOTE,
        "channels": arr(STR, 20, 0),
        "industry": STR,
        "geography": STR,
        "business_type": enum("b2b", "b2c", "b2b2c", "marketplace", "unknown"),
        "stage": enum("idea", "validation", "prototype", "mvp", "launched", "scaling"),
        "resources": RESOURCES,
        "demand_evidence": arr(DEMAND, 30, 0),
        "willingness_to_pay": arr(WTP, 30, 0),
        "startup_costs": LINES,
        "technical_requirements": NOTE,
        "regulatory_notes": NOTE,
        "operations_notes": NOTE,
        "competitors": arr(STR, 40, 0),
        "assumptions": arr(NOTE, 30, 0),
    },
    [],
)


def check_schema(data: Any, schema: dict, output: bool = False) -> None:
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
    run: Callable
    permission: str | None = None
    category: str = "analysis"

    def operations(self) -> list[str]:
        return [s["properties"]["operation"]["const"] for s in self.inputs.get("oneOf", [])]

    def describe(self) -> dict:
        return {
            "name": self.name,
            "purpose": self.purpose,
            "category": self.category,
            "operations": self.operations(),
            "input_schema": self.inputs,
            "output_schema": BUNDLE,
            "required_permissions": [self.permission] if self.permission else [],
            "failure_handling": "Structured task error. A failed step publishes no unchecked output.",
            "test_coverage": TOOL_TESTS[self.name],
        }


TOOL_TESTS = {
    "business_idea_validator": "tests.test_modules.IdeaValidationTests",
    "opportunity_comparator": "tests.test_modules.IdeaValidationTests.test_opportunity_comparison",
    "market_sizing_calculator": "tests.test_calculators.MarketSizingTests",
    "competitor_comparison_builder": "tests.test_modules.CompetitorTests",
    "customer_segmentation_assistant": "tests.test_modules.CustomerTests",
    "business_model_analyzer": "tests.test_modules.BusinessModelTests",
    "product_prioritization_calculator": "tests.test_calculators.ProductTests",
    "pricing_scenario_calculator": "tests.test_calculators.PricingTests",
    "marketing_metric_calculator": "tests.test_calculators.MarketingTests",
    "business_calculator": "tests.test_calculators.BusinessMathTests",
    "strategic_framework_generator": "tests.test_modules.FrameworkTests",
    "business_risk_evaluator": "tests.test_modules.FrameworkTests.test_risk_register",
    "authorized_research_adapter": "tests.test_research.ResearchTests",
    "csv_analyzer": "tests.test_research.CsvTests",
    "roadmap_generator": "tests.test_modules.RoadmapTests",
    "business_report_generator": "tests.test_agent.AgentTests.test_report_generator_and_delegation_controls",
}
