"""Typed catalog. Every entry is invoked through the same grant check."""

import math
import re
from collections import Counter
from dataclasses import dataclass

from .schemas import Status, TaskError


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    permission: str
    fields: tuple = ()
    required: tuple = ()
    effect: str = "read"
    uses_index: bool = True

    def describe(self):
        props = {k: {"type": JSON_TYPES[TYPES[k]]} for k in self.fields}
        if "edit" in props:
            props["edit"] = {
                "type": "object",
                "properties": {k: {"type": "string"} for k in ("path", "old", "new")},
                "required": ["path", "old", "new"],
                "additionalProperties": False,
            }
        if "cases" in props:
            props["cases"] = {
                "type": "array",
                "maxItems": 64,
                "items": {
                    "type": "object",
                    "required": ["file", "symbol", "args", "expected"],
                    "properties": {
                        "file": {"type": "string"},
                        "symbol": {"type": "string"},
                        "args": {"type": "array", "items": {"type": "number"}},
                        "expected": {"type": "number"},
                    },
                    "additionalProperties": False,
                },
            }
        output = OUTPUT[self.name]
        return {
            "name": self.name,
            "description": self.description,
            "required_permission": self.permission,
            "side_effect": self.effect,
            "input_schema": {
                "type": "object",
                "properties": props,
                "additionalProperties": False,
                "required": list(self.required),
            },
            "output_schema": {
                "type": "object",
                "properties": {k: {"type": JSON_TYPES[t]} for k, t in output.items()},
                "required": list(output),
            },
            "timeout": "bounded by request deadline",
            "resource_limits": {"entries": 16000, "indexed_files": 600, "bytes_read": 12582912},
            "error_handling": "Structured TaskError; no automatic modification retry.",
            "verification": "Returned evidence, path digests or individual test outcomes.",
        }

    def validate(self, inputs):
        if (
            not isinstance(inputs, dict)
            or set(inputs) - set(self.fields)
            or set(self.required) - set(inputs)
            or any(type(v) is not TYPES[k] for k, v in inputs.items())
        ):
            raise TaskError("tool_inputs", f"Invalid inputs for {self.name}.")

    def validate_output(self, data):
        if not isinstance(data, dict) or any(
            type(data.get(k)) is not kind for k, kind in OUTPUT[self.name].items()
        ):
            raise TaskError(
                "tool_output", "The engineering tool returned an invalid result.", Status.FAILED
            )


JSON_TYPES = {str: "string", list: "array", dict: "object", int: "integer", float: "number"}
OUTPUT = {
    "repository_scan": {"files": int, "languages": dict, "tests": list},
    "source_reader": {"path": str, "sha256": str, "excerpt": str},
    "file_metadata": {"path": str, "bytes": int, "sha256": str},
    "symbols": {"symbols": list},
    "dependencies": {"manifests": dict, "issues": list},
    "architecture": {"overview": dict, "edges": list, "findings": list},
    "quality": {"observations": list, "total": int},
    "debug": {"verification": dict, "findings": list},
    "storage": {"bytes": int, "duplicates": list, "bytes_by_class": dict},
    "git_diff": {"status": str},
    "contracts": {"observations": list},
    "profile": {"index_wall_seconds": float, "files": int},
    "plan": {"sequence": list, "acceptance": list},
    "documentation": {"markdown": str, "evidence": dict},
    "propose": {"patches": list},
    "apply_patch": {"checkpoint": str, "path": str, "diff": str},
    "rollback": {"checkpoint": str, "restored_sha256": str},
    "verify": {"checks": list, "passed": int, "failed": int},
    "test_snapshot": {"sha256": str, "files": dict},
    "isolated_tests": {"status": str},
    "regression_test": {"source": str, "current_checks": dict},
    "knowledge": {"references": list},
}


TYPES = {"path": str, "query": str, "log": str, "edit": dict, "cases": list, "checkpoint": str}
CATALOG = [
    Tool(
        "repository_scan",
        "Discover repository structure, languages, frameworks, tests and entry points.",
        "file_read",
    ),
    Tool(
        "source_reader",
        "Read one bounded section of an authorized source file.",
        "file_read",
        ("path",),
        ("path",),
        uses_index=False,
    ),
    Tool(
        "file_metadata",
        "Inspect size and SHA-256 of one eligible source file.",
        "file_read",
        ("path",),
        ("path",),
        uses_index=False,
    ),
    Tool("symbols", "Locate function and class definitions.", "file_read", ("query",)),
    Tool(
        "dependencies", "Inventory dependencies, version constraints and reproducibility.", "file_read"
    ),
    Tool(
        "architecture",
        "Map module dependencies and detect cyclic imports or excessive coupling.",
        "file_read",
    ),
    Tool(
        "quality",
        "Find dead code, duplicate implementations, wrappers and complexity risks.",
        "file_read",
    ),
    Tool(
        "debug",
        "Reproduce a failing numeric check and classify traceback evidence.",
        "file_read",
        ("log", "cases"),
    ),
    Tool(
        "storage",
        "Audit disk space, identify duplicate files and generated artifacts.",
        "file_read",
        uses_index=False,
    ),
    Tool(
        "git_diff",
        "Compare a working source file with its loose Git HEAD blob.",
        "file_read",
        ("path",),
        ("path",),
        uses_index=False,
    ),
    Tool("contracts", "Review API routes, SQL schema assumptions and documentation links.", "file_read"),
    Tool("profile", "Measure index latency and identify static performance candidates.", "file_read"),
    Tool(
        "plan",
        "Develop an incremental engineering plan, acceptance criteria and recovery strategy.",
        "file_read",
        ("query",),
    ),
    Tool("documentation", "Generate a source-grounded repository guide in Markdown.", "file_read"),
    Tool(
        "propose",
        "Generate a targeted diff for an explicit edit or supported diagnostic.",
        "file_read",
        ("edit", "cases", "log"),
    ),
    Tool(
        "apply_patch",
        "Apply a reviewed hash-bound patch and create a recovery checkpoint.",
        "file_write",
        ("edit",),
        ("edit",),
        "write",
        False,
    ),
    Tool(
        "rollback",
        "Restore a checkpoint after checking for intervening edits.",
        "file_write",
        ("checkpoint",),
        ("checkpoint",),
        "write",
        False,
    ),
    Tool(
        "verify",
        "Execute bounded numeric regression tests and collect actual outcomes.",
        "test_run",
        ("cases",),
        effect="test",
    ),
    Tool("test_snapshot", "Prepare a review digest of the isolated Python test inputs.", "file_read"),
    Tool(
        "isolated_tests",
        "Run a reviewed Python snapshot using a host-approved isolated runner.",
        "test_run",
        effect="test",
    ),
    Tool(
        "regression_test",
        "Generate runnable regression assertions from explicit input/output examples.",
        "file_read",
        ("cases",),
        ("cases",),
    ),
    Tool(
        "knowledge",
        "Retrieve relevant official engineering references.",
        "knowledge_read",
        ("query",),
        uses_index=False,
    ),
]
REGISTRY = {t.name: t for t in CATALOG}
READ = frozenset(
    t.name for t in CATALOG if t.effect == "read" and t.name not in {"propose", "test_snapshot"}
)


def authorize(tool, req, host):
    if (
        tool.name not in host.allowed_tools
        or tool.name not in req.allowed_tools
        or tool.permission not in host.permissions
    ):
        raise TaskError(
            "permission_denied", f"Missing task or host grant for {tool.name}.", Status.BLOCKED
        )
    if (
        tool.name == "propose"
        and host.mode != "propose"
        or tool.effect == "write"
        and host.mode != "implement"
        or tool.effect == "test"
        and host.mode not in {"verify", "implement"}
    ):
        raise TaskError("mode_denied", f"The host mode does not permit {tool.name}.", Status.BLOCKED)
    if tool.permission in {"file_write", "test_run"} and "file_read" not in host.permissions:
        raise TaskError(
            "permission_denied",
            "Reading the selected project requires a host file_read grant.",
            Status.BLOCKED,
        )
    restrictions = set(req.constraints)
    if (
        "read_only" in restrictions
        and tool.effect != "read"
        or "no_files" in restrictions
        and tool.name != "knowledge"
        or "no_tests" in restrictions
        and (tool.effect == "test" or tool.name in {"debug", "propose", "regression_test"})
    ):
        raise TaskError("constraint_denied", "Task restrictions exclude this operation.", Status.BLOCKED)


# Retrieve by similarity to examples as well as literal tool names. No model call needed.
INTENTS = {
    "storage": "disk space huge bloated gigabytes duplicates largest large files taking up gigabytes storage clean cache",
    "architecture": "architecture architectural weaknesses coupling circular imports cycle layout components relationships structure design dependencies between modules",
    "dependencies": "dependency dependencies versions requirements pins packages lockfiles libraries installed",
    "debug": "debug debugging investigate failing failure failed broken crashes error traceback exception wrong incorrect calculation unexpected result",
    "quality": "dead code unused duplicate complexity redundant overengineering unnecessary wrappers static code review",
    "profile": "latency slow sluggish freezes performance profiling hot bottleneck speed memory optimizations",
    "documentation": "document documentation readme describe onboarding setup guide",
    "contracts": "api endpoints openapi websocket request routes sql table schema documentation links",
    "plan": "plan implement add build feature frontend backend migration refactor design application database mobile roadmap change",
    "symbols": "symbol symbols classes functions declarations definition locate where defined",
    "knowledge": "official references sources learn reference retrieval",
    "repository_scan": "project inventory scan overview repository codebase technologies programming languages framework startup entry points",
}


def route(query):
    words = Counter(re.findall(r"[a-z0-9]+", query.lower()))
    best, value = "repository_scan", 0
    for name, sample in INTENTS.items():
        vocab = Counter(sample.split())
        score = sum(min(n, vocab[w]) for w, n in words.items()) / math.sqrt(len(vocab))
        if score > value:
            best, value = name, score
    return best
