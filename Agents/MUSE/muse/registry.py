"""Discoverable tools and closed input contracts shared by CLI and agent."""

from dataclasses import dataclass
from importlib.resources import files

from .assets import MAX_FILES
from .briefs import BRIEF, MODE_TERMS, extract
from .contracts import arr, enum, obj
from .experience import (
    DATASET,
    DIM,
    MOTION_SCHEMA,
    SCENE_SCHEMA,
    VECTOR,
    hub,
    motion,
    validate_layout,
    validate_motion,
    validate_scene,
)
from .review import ELEMENT, accessibility, revise
from .schemas import strict_json
from .system import (
    COLOR,
    INPUT_COLOR,
    SHORT,
    contrast,
    convert,
    palette,
    spacing,
    tokens,
    typography,
    validate_tokens,
)

OBJECT = {"type": "object", "maxProperties": 128}
BOOL = {"type": "boolean"}
TEXT = {"type": "string", "minLength": 1, "maxLength": 8000}
MODE = enum(*MODE_TERMS)
THEME = enum("light", "dark", "high-contrast")
FORMATS = enum("json", "html", "scene-html", "css", "md", "svg")
NAME = {"type": "string", "minLength": 1, "maxLength": 120, "pattern": r"^[\w. -]+$"}
NAMES = arr(NAME, MAX_FILES, 0)
ID = {"type": "string", "pattern": "^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,95}$"}
INT = {"type": "integer", "minimum": 0, "maximum": 8192}
POINT = arr(INT, 2, 2)
SAMPLE = obj(
    {"label": SHORT, "foreground": POINT, "background": POINT, "large_text": BOOL},
    ["label", "foreground", "background"],
)
SAMPLES = {
    "type": "object",
    "propertyNames": NAME,
    "additionalProperties": arr(SAMPLE, 24, 0),
    "maxProperties": 8,
}
SCENE_IN = obj(
    {
        "dimensions_mm": DIM,
        "geometry": enum("reference proxy", "box", "cylinder", "plane"),
        "parts": arr(
            obj(
                {
                    "id": ID,
                    "parent": ID,
                    "geometry": enum("box", "cylinder", "plane"),
                    "position": VECTOR,
                    "rotation_degrees": VECTOR,
                    "dimensions_mm": DIM,
                    "material": SHORT,
                },
                ["id", "geometry"],
            ),
            11,
            0,
        ),
        "faces": {
            "type": "object",
            "propertyNames": NAME,
            "maxProperties": 8,
            "additionalProperties": enum("front", "rear", "unassigned"),
        },
    },
    [],
)
REV = obj(
    {
        "approved": OBJECT,
        "path": arr({"oneOf": [SHORT, INT]}, 8, 2),
        "value": {"type": ["string", "number", "boolean"]},
        "feedback": SHORT,
    }
)
DESIGN_IN = obj(
    {
        "mode": MODE,
        "brief": BRIEF,
        "theme": THEME,
        "references": NAMES,
        "samples": SAMPLES,
        "elements": arr(ELEMENT, 64, 0),
        "scene": SCENE_IN,
        "visual": OBJECT,
        "dataset": DATASET,
        "image_size": arr({"type": "integer", "minimum": 16, "maximum": 2048}, 2, 2),
        "use_model": BOOL,
        "multimodal": BOOL,
        "generate_image": BOOL,
        "export": FORMATS,
        "approved": OBJECT,
        "revision": REV,
        "memory_id": ID,
        "render": enum("specification", "heavyweight"),
        "persist": obj(
            {
                "id": ID,
                "expected_version": INT,
                "source": SHORT,
                "days": {"type": "integer", "minimum": 1, "maximum": 365},
            },
            ["id", "expected_version", "source"],
        ),
    },
    [],
)


def knowledge(query):
    notes = strict_json(files("muse").joinpath("knowledge.json").read_text(encoding="utf8"))
    ranked = sorted(
        ((sum(t in query.lower() for t in note["terms"]), note["id"], note) for note in notes), reverse=True
    )
    return {"notes": [n for score, _, n in ranked if score][:4]}


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    inputs: dict
    outputs: dict
    function: object = None
    permission: str | None = None

    def describe(self):
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.inputs,
            "output_schema": self.outputs,
            "required_permissions": [self.permission] if self.permission else [],
            "resource_limits": "100000-character envelope; 8 references; 6 MiB and 8 MP per raster; 12 steps.",
            "timeout": "Protocol deadline_seconds, maximum 3600; model_timeout defaults to 15 seconds.",
            "error_handling": "Structured TaskError or input rejection before accepting output.",
            "verification": "Closed inputs, output schema and domain constraints.",
            "test_coverage": "tests/test_registry.py and tests/test_agent.py",
        }


def record(**fields):
    return obj(fields)


def described(required):
    return {"type": "object", "required": required}


TOOLS = [
    Tool(
        "design_package",
        "Produce a validated design package for the selected creative mode.",
        DESIGN_IN,
        described(["schema_version", "mode", "brief", "tokens"]),
    ),
    Tool(
        "design_brief",
        "Extract a structured brief.",
        obj({"query": TEXT, "objective": TEXT, "brief": BRIEF}, ["query", "objective"]),
        described(["purpose", "open_questions"]),
        lambda query, objective, brief=None: extract(query, objective, brief or {}, []),
    ),
    Tool(
        "color_converter",
        "Convert HEX, RGB or HSL.",
        INPUT_COLOR,
        described(["hex", "rgb", "hsl"]),
        lambda **c: convert(c),
    ),
    Tool(
        "palette_generator",
        "Harmonize hues around a primary color.",
        obj({"primary": COLOR, "scheme": enum("analogous", "complementary", "monochromatic")}, ["primary"]),
        record(colors=arr(COLOR, 3, 3)),
        lambda **k: {"colors": palette(**k)},
    ),
    Tool(
        "contrast_calculator",
        "Measure opaque sRGB contrast.",
        obj({"foreground": COLOR, "background": COLOR}),
        record(ratio={"type": "number", "minimum": 1, "maximum": 21}),
        lambda **k: {"ratio": contrast(**k)},
    ),
    Tool(
        "typography_scale",
        "Generate a type hierarchy.",
        obj(
            {
                "base": {"type": "number", "minimum": 12, "maximum": 28},
                "ratio": {"type": "number", "minimum": 1.05, "maximum": 1.6},
                "editorial": BOOL,
            },
            [],
        ),
        described(["sizes", "leading"]),
        typography,
    ),
    Tool(
        "spacing_scale",
        "Generate an eight-step spacing scale.",
        obj({"unit": {"type": "integer", "minimum": 2, "maximum": 12}}, []),
        record(pixels=arr(INT, 8, 8)),
        lambda **k: {"pixels": spacing(**k)},
    ),
    Tool(
        "design_tokens",
        "Generate semantic tokens.",
        obj({"primary": COLOR, "theme": THEME, "editorial": BOOL}, []),
        described(["color", "space", "type"]),
        tokens,
    ),
    Tool(
        "token_validator",
        "Validate token roles, contrast pairs and scales.",
        obj({"tokens": OBJECT}),
        described(["valid"]),
        lambda tokens: validate_tokens(tokens),
    ),
    Tool(
        "layout_validator",
        "Check screen identities, responsive columns and component focus states.",
        obj({"layout": OBJECT}),
        described(["valid"]),
        lambda layout: validate_layout(layout),
    ),
    Tool(
        "accessibility_checker",
        "Review declared interface properties.",
        obj({"elements": arr(ELEMENT, 64, 0)}),
        described(["findings", "manual"]),
        accessibility,
    ),
    Tool(
        "timeline_builder",
        "Build a bounded, cancelable transition.",
        obj(
            {
                "target": SHORT,
                "trigger": SHORT,
                "duration_ms": {"type": "integer", "minimum": 0, "maximum": 1000},
            },
            [],
        ),
        MOTION_SCHEMA,
        motion,
    ),
    Tool(
        "timeline_validator",
        "Check timeline structure and keyframe order.",
        obj({"timeline": MOTION_SCHEMA}),
        described(["valid"]),
        validate_motion,
    ),
    Tool(
        "scene_validator",
        "Check scene hierarchy, units and resource budgets.",
        obj({"scene": SCENE_SCHEMA}),
        described(["valid"]),
        lambda scene: validate_scene(scene),
    ),
    Tool(
        "hub_validator",
        "Validate a native Visual Hub document.",
        obj({"document": OBJECT}),
        described(["document", "validation_status"]),
        hub,
    ),
    Tool(
        "design_revision",
        "Apply one targeted change and compute rollback fingerprints.",
        REV,
        described(["design", "revision"]),
        revise,
    ),
    Tool(
        "creative_reference",
        "Retrieve lightweight source notes.",
        obj({"query": TEXT}),
        record(notes=arr(OBJECT, 4, 0)),
        knowledge,
    ),
    Tool(
        "asset_inspector",
        "Inspect and hash authorized file snapshots; detect duplicates.",
        obj({"references": NAMES}),
        described(["assets"]),
        permission="file_read",
    ),
    Tool(
        "svg_sanitizer",
        "Check a named SVG against the static allowlist.",
        obj({"reference": NAME}),
        described(["nodes"]),
        permission="file_read",
    ),
    Tool(
        "image_optimizer",
        "Export a bounded, metadata-free PNG thumbnail.",
        obj({"reference": NAME}),
        described(["ref", "sha256"]),
        permission="artifact_write",
    ),
    Tool(
        "asset_registry",
        "Record provenance, version and duplicate evidence.",
        obj({"reference": NAME, "license": SHORT, "usage": SHORT}),
        described(["version", "sha256"]),
        permission="asset_register",
    ),
    Tool(
        "asset_history",
        "Review the last 64 registered versions of a named project asset.",
        obj({"reference": NAME}),
        described(["history"]),
        permission="asset_register",
    ),
    Tool(
        "prototype_exporter",
        "Export a validated package to a host-owned artifact.",
        obj({"design": OBJECT, "format": FORMATS}),
        described(["ref", "sha256"]),
        permission="artifact_write",
    ),
    Tool(
        "model_consult",
        "Develop a schema-bound visual direction using the injected gateway.",
        obj({}),
        described(["concept", "composition", "tradeoff"]),
        permission="model_use",
    ),
    Tool(
        "image_generation",
        "Generate one explicitly approved image through a host provider.",
        obj(
            {
                "prompt": TEXT,
                "dimensions": arr({"type": "integer", "minimum": 16, "maximum": 2048}, 2, 2),
                "references": NAMES,
            },
            ["prompt", "dimensions"],
        ),
        described(["ref", "sha256"]),
        permission="image_generate",
    ),
    Tool(
        "memory_read",
        "Review approved project records.",
        obj({"id": ID, "kind": enum("memory", "design")}, ["id"]),
        described(["history"]),
        permission="memory_read",
    ),
    Tool(
        "memory_write",
        "Save approved scoped memory with an expected version.",
        obj(
            {
                "id": ID,
                "value": OBJECT,
                "source": SHORT,
                "expected_version": INT,
                "days": {"type": "integer", "minimum": 1, "maximum": 365},
            }
        ),
        described(["version"]),
        permission="memory_write",
    ),
    Tool(
        "design_history",
        "Record a validated package version.",
        obj(
            {
                "id": ID,
                "design": OBJECT,
                "source": SHORT,
                "expected_version": INT,
                "days": {"type": "integer", "minimum": 1, "maximum": 365},
            },
            ["id", "design", "source", "expected_version"],
        ),
        described(["version"]),
        permission="design_write",
    ),
    Tool(
        "memory_delete",
        "Delete all versions of one explicitly approved memory record.",
        obj({"id": ID}),
        described(["deleted"]),
        permission="memory_delete",
    ),
]
REGISTRY = {t.name: t for t in TOOLS}
