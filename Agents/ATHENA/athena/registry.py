"""Discoverable schemas and a closed dispatch table. No wire-supplied module names."""

from dataclasses import dataclass
from functools import partial
from importlib import import_module

from . import (
    curriculum,
    extensions,
    assessment,
    chemistry,
    computing,
    documents,
    physics,
    planning,
    teaching,
    visuals,
)
from .validation import STR, CHECK, SOURCE, TEXT, arr, enum, obj, check_schema


def integer(low, high):
    return {"type": "integer", "minimum": low, "maximum": high}


def number(low=-1e9, high=1e9):
    return {"type": "number", "minimum": low, "maximum": high}


BOOL = {"type": "boolean"}


def mapping(value, limit=16):
    return {"type": "object", "additionalProperties": value, "maxProperties": limit, "propertyNames": STR}


RESULT = obj(
    {
        "answer": TEXT,
        "data": {"type": "object"},
        "steps": arr(TEXT, 120, 0),
        "checks": arr(CHECK, 120, 0),
        "assumptions": arr(TEXT, 100, 0),
        "limitations": arr(TEXT, 100, 0),
        "sources": arr(SOURCE, 100, 0),
    }
)
REGISTRY = {}


@dataclass(frozen=True)
class Tool:
    name: str
    inputs: dict
    method: str
    run: object
    worker: bool = False
    permission: str | None = None

    def describe(self):
        return {
            "name": self.name,
            "description": self.method,
            "methodology": self.method,
            "input_schema": self.inputs,
            "output_schema": RESULT,
            "permission": self.permission,
            "resource_limits": {"input": self.inputs, "worker_seconds": 8 if self.worker else None},
            "error_handling": "Invalid or missing input requests clarification. Worker exhaustion returns a partial result.",
            "verification_method": "Exact checks, evidence or model assumptions are reported per result.",
            "test_coverage": "tests/test_academics.py; tests/test_agent.py; athena/evaluation.py",
        }


def register(name, fields, required, method, handler=None, *, worker=False, permission=None):
    REGISTRY[name] = Tool(name, obj(fields, required), method, handler, worker, permission)


def lazy_math(op, **kwargs):
    return import_module(".mathematics", __package__).symbolic(op, **kwargs)


for name, op in {
    "expression_evaluator": "simplify",
    "equation_solver": "solve",
    "differentiate": "differentiate",
    "integrate": "integrate",
    "identity_checker": "identity",
    "factor": "factor",
    "expand": "expand",
    "approximate": "approximate",
}.items():
    fields = {"expr": STR, "variable": enum(*"xyztabcnh")}
    if op == "solve":
        fields["domain"] = enum("real", "complex")
    register(
        name,
        fields,
        ["expr"],
        f"Bounded symbolic {op} using the original expression restrictions.",
        partial(lazy_math, op),
        worker=True,
    )
register(
    "matrix",
    {"operation": enum("inverse", "determinant", "rank", "transpose"), "rows": arr(arr(number(), 6), 6)},
    None,
    "Exact rational matrix operations.",
    lambda **kw: import_module(".mathematics", __package__).matrix(**kw),
    worker=True,
)
units = enum(*physics.U)
for name, flag in [("unit_conversion", False), ("dimensional_analysis", True)]:
    register(
        name,
        {"value": number(), "unit": units, "target": units},
        None,
        "Compare SI dimensions and apply unit scale factors.",
        partial(physics.convert, dimensions_only=flag),
    )
register(
    "physics",
    {"formula": enum(*physics.FORMULAS), "values": mapping(obj({"value": number(), "unit": units}))},
    None,
    "Evaluate dimensional terms and check conditions of the chosen physical law.",
    physics.calculate,
)
register(
    "formula_registry",
    {"search": STR},
    [],
    "Search laws, symbols, units, conditions, related formulas and common mistakes.",
    physics.formula_sheet,
)
register(
    "constant_lookup",
    {"symbol": enum(*physics.CONSTANTS)},
    None,
    "Look up exact SI defining constants.",
    physics.constant,
)
register(
    "balance",
    {"equation": STR},
    None,
    "Integer nullspace and atom-by-atom conservation for classroom equations.",
    chemistry.balance,
    worker=True,
)
register(
    "molecular_mass",
    {"formula": STR, "grams": number(0)},
    ["formula"],
    "Sum CIAAW atomic weights and optionally convert grams to moles.",
    chemistry.molecular_mass,
)
register(
    "stoichiometry",
    {"equation": STR, "given": STR, "target": STR, "moles": number(0)},
    None,
    "Use a verified positive atom balance and the coefficient ratio.",
    chemistry.stoichiometry,
    worker=True,
)
register(
    "formal_charge",
    {"valence": integer(0, 8), "nonbonding": integer(0, 8), "bonding": integer(0, 12)},
    None,
    "Count assigned electrons in a supplied Lewis structure.",
    lambda **kw: charge(**kw),
)


def charge(valence, nonbonding, bonding):
    from .output import answer

    if bonding % 2:
        raise ValueError("Supply paired bonding electrons for this Lewis model.")
    v = valence - nonbonding - bonding // 2
    return answer(
        str(v),
        data={"value": v},
        steps=["formal charge = valence electrons − nonbonding electrons − bonding electrons/2"],
    )


register(
    "teach",
    {
        "topic": enum(*sorted(teaching.CARDS.keys() | teaching.DERIVATIONS.keys())),
        "mode": enum(*teaching.MODES),
        "confused": BOOL,
        "attempt": integer(0, 100),
        "concise": BOOL,
    },
    ["topic"],
    "Choose a worked explanation, derivation, analogy or guided prompt.",
    teaching.teach,
)
register(
    "algorithm_trace",
    {
        "algorithm": enum("sum", "insertion_sort", "binary_search"),
        "values": arr(number(), 40, 0),
        "target": number(),
    },
    ["algorithm", "values"],
    "Trace a built-in algorithm and independently check its final state.",
    computing.trace,
)
TICKET = {
    "topic": enum(*assessment.TOPICS),
    "seed": integer(0, 1000000),
    "difficulty": enum("beginner", "standard", "advanced"),
    "style": enum(*assessment.FORMATS),
}
register(
    "practice",
    dict(**TICKET, show_key=BOOL),
    ["topic"],
    "Generate an original reproducible practice item and validate MCQ options.",
    assessment.question,
    worker=True,
)
register(
    "assessment",
    {"ticket": obj(TICKET), "response": STR, "unit": STR, "work": arr(STR, 8, 0)},
    ["ticket", "response"],
    "Regenerate the key, compare domains, units and intermediate equalities or return a written rubric.",
    assessment.evaluate,
    worker=True,
)
register(
    "visualization",
    {
        "kind": enum(
            "ellipse",
            "circle",
            "function",
            "motion",
            "oscillation",
            "waves",
            "circuit",
            "probability",
            "neuron",
            "tetrahedron",
            "ball",
            "vectors",
            "electric_field",
            "orbital",
        ),
        "params": mapping({"oneOf": [number(), STR]}, 5),
    },
    ["kind", "params"],
    "Sample a bounded analytical model and return renderer-neutral controls and coordinates.",
    visuals.chart,
    worker=True,
)
register(
    "study_plan",
    {
        "topics": arr(STR, 20),
        "minutes": integer(5, 180),
        "days": integer(1, 42),
        "start": STR,
        "exam": STR,
        "needs_review": arr(STR, 20, 0),
        "prerequisites": mapping(arr(STR, 8, 0)),
        "unavailable": arr(STR, 42, 0),
    },
    ["topics", "minutes"],
    "Order prerequisites, schedule within available time, leave breaks and identify uncovered topics.",
    planning.plan,
)
register(
    "revision",
    {
        "card": STR,
        "quality": enum("again", "hard", "good", "easy"),
        "previous_days": integer(0, 120),
        "intensity": enum("light", "normal", "frequent"),
        "today": STR,
    },
    ["card", "quality"],
    "Compute the next review from learner feedback and the previous interval.",
    planning.review,
)
register(
    "curriculum",
    {"curriculum": STR, "year": integer(1900, 2100), "topic": STR},
    None,
    "Retrieve only dated, sourced syllabus entries.",
    curriculum.lookup,
)
register(
    "document_search",
    {
        "query": STR,
        "marks": arr(integer(1, 100), 15),
        "through": STR,
        "offset": integer(0,100000),
        "textbook": STR,
        "bank": STR,
        "kind": enum("any", "heading", "question", "answer", "formula", "passage"),
    },
    [],
    "Search authorized text, metadata and ordered textbook headings with citation locators.",
    worker=True,
    permission="file_read",
)
register(
    "image_read",
    {"file": STR},
    None,
    "Ask an authorized multimodal gateway to transcribe a single approved image.",
    permission="image_upload",
)
register(
    "profile",
    {
        "scope": STR,
        "operation": enum("review", "export", "save", "correct", "delete"),
        "id": STR,
        "kind": enum("preference", "goal", "formula"),
        "value": STR,
    },
    ["scope", "operation"],
    "Review, correct, delete or export host-scoped records.",
    permission="scoped_memory",
)

register(
    "statistics",
    {"values": arr(number(), 150)},
    None,
    "Compute rational sample and population statistics.",
    extensions.stats,
)
register(
    "combinatorics",
    {"n": integer(0, 100), "r": integer(0, 100), "ordered": BOOL},
    ["n", "r"],
    "Count ordered or unordered selections without replacement.",
    extensions.combinatorics,
)
register(
    "fact_check",
    {"symbol": enum(*physics.CONSTANTS), "value": STR, "unit": STR},
    None,
    "Compare an exact SI claim with its published value and unit.",
    extensions.fact_check,
)
register(
    "flashcard",
    {"topic": enum(*teaching.CARDS), "flip": BOOL},
    ["topic"],
    "Retrieve an original concept card for active recall.",
    extensions.flashcard,
)
register(
    "practice_exam",
    {
        "topics": arr(enum(*assessment.TOPICS), 8),
        "count": integer(1, 16),
        "seed": TICKET["seed"],
        "difficulty": TICKET["difficulty"],
        "minutes": integer(2, 120),
    },
    ["topics"],
    "Generate a timed mixed-topic practice specification with reproducible item keys.",
    extensions.exam,
    worker=True,
)
register(
    "bond_order",
    {"bonding": integer(0, 40), "antibonding": integer(0, 40)},
    None,
    "Compute model bond order from supplied orbital occupancies.",
    extensions.bond_order,
)


register(
    "first_principles",
    {"expr": STR},
    None,
    "Form and simplify a difference quotient and verify its limit.",
    lambda **kw: import_module(".mathematics", __package__).first_principles(**kw),
    worker=True,
)
register(
    "practice_validator",
    {"ticket": obj(TICKET), "options": arr(STR, 8, 2)},
    None,
    "Check submitted options against a regenerated key for distinct answers and exactly one solution.",
    assessment.validate_options,
    worker=True,
)


def run_local(name, inputs, files=None):
    tool = REGISTRY[name]
    check_schema(inputs, tool.inputs)
    if name == "document_search":
        result = documents.search_documents(files or {}, **inputs)
    else:
        result = tool.run(**inputs)
    check_schema(result, RESULT, output=True)
    return result
