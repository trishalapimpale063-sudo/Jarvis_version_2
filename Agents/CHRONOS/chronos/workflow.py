"""Bounded declarative workflow format. Only registered operation names are accepted."""

from __future__ import annotations

import hashlib
import itertools
import json
import re
from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, datetime
from graphlib import CycleError, TopologicalSorter
from zoneinfo import ZoneInfo

from .schemas import valid_id

ROLES = {
    "atlas": "cost assessment",
    "titan": "business requirements",
    "forge": "engineering",
    "oracle": "research",
    "nexus": "strategic review",
    "athena": "academic preparation",
    "quantum": "data analysis",
    "muse": "creative design",
    "sentinel": "defensive review",
    "chronos": "operational planning",
}
# A model can request additional restrictions, never weaken the operation floor.
OPERATIONS = {
    "specialist_review": "delegate",
    "prepare_artifact": "delegate",
    "verify": "verify",
    "approval": "approve",
    "local_update": "local_write",
    "external_action": "external_action",
}
EFFECTFUL = {"external_action", "local_update"}
SECRET = re.compile(
    r"(?i)(?:-----BEGIN [\w ]*PRIVATE KEY-----|\bBearer\s+[\w.~-]{8,}|\bsk-[\w-]{16,}|\b(?:password|api[_-]?key|client[_-]?secret)\s*[:=]\s*[^\s]{4,}|://[^/\s]+:[^/\s]+@)"
)


def safe_text(value):
    require(not SECRET.search(value), "Use a scoped reference in place of credential material.")
    return value


class WorkflowError(ValueError):
    """A bounded diagnostic suitable for returning to the caller."""


def require(test, message):
    if not test:
        raise WorkflowError(message)


def integer(value, low, high, name):
    require(type(value) is int and low <= value <= high, f"Invalid {name}.")
    return value


def string(value, name, limit=2000):
    require(isinstance(value, str) and 0 < len(value.strip()) <= limit, f"Invalid {name}.")
    return safe_text(value)


def identifier(value):
    require(valid_id(value), "Invalid identifier.")
    return safe_text(value)


def strings(values, name, ids=False):
    require(type(values) is list and len(values) <= 128, f"Invalid {name}.")
    result = [identifier(v) if ids else string(v, name) for v in values]
    require(len(set(result)) == len(result), f"Duplicate {name}.")
    return result


def units(value, name, maximum=10**9):
    require(type(value) is dict and len(value) <= 32, f"Invalid {name}.")
    return {identifier(k): integer(v, 0, maximum, name) for k, v in value.items()}


def stamp(value):
    require(isinstance(value, str), "An ISO timestamp with an offset is required.")
    dt = datetime.fromisoformat(value)
    require(dt.utcoffset() is not None, "An explicit UTC offset is required.")
    return dt.astimezone(UTC)


def availability_windows(windows, limit=128):
    require(type(windows) is list and len(windows) <= limit, "Invalid availability.")
    intervals = []
    for pair in windows:
        require(type(pair) is list and len(pair) == 2, "Invalid availability interval.")
        start, end = map(stamp, pair)
        require(start < end, "Empty availability interval.")
        intervals.append((start, end))
    intervals.sort()
    require(
        all(a[1] <= b[0] for a, b in itertools.pairwise(intervals)), "Overlapping availability windows."
    )
    return intervals


def fingerprint(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def construct(cls, raw):
    require(
        type(raw) is dict and set(raw) <= {f.name for f in fields(cls)},
        f"Unknown or invalid {cls.__name__} field.",
    )
    try:
        return cls(**raw)
    except TypeError as exc:
        raise ValueError(f"Missing required {cls.__name__} field.") from exc


@dataclass
class Task:
    id: str
    title: str
    specialist: str
    output: str
    criteria: list[str]
    minutes: int
    objective: str = ""
    description: str = ""
    inputs: list[str] = field(default_factory=list)
    needs: list[str] = field(default_factory=list)
    optional: list[str] = field(default_factory=list)  # wait, continue after terminal failure/skip
    when: dict = field(default_factory=dict)  # verified predecessor outcome must match
    operation: str = "specialist_review"
    action: dict = field(default_factory=dict)
    permissions: list[str] = field(default_factory=list)
    priority: int = 3
    importance: int = 0
    impact: int = 0
    risk: int = 0
    resources: dict = field(default_factory=dict)
    costs: dict = field(default_factory=dict)
    attempts: int = 1
    timeout_seconds: int = 600
    deadline: str | None = None
    earliest: str | None = None
    weight: int | None = None

    @classmethod
    def parse(cls, raw):
        t = construct(cls, raw)
        identifier(t.id)
        string(t.title, "title", 240)
        string(t.output, "output")
        require(isinstance(t.specialist, str) and t.specialist in ROLES, "Unknown specialist.")
        require(isinstance(t.operation, str) and t.operation in OPERATIONS, "Unsupported operation.")
        require(type(t.action) is dict, "Invalid action binding.")
        if t.action:
            require(
                t.operation in EFFECTFUL and set(t.action) == {"tool", "target", "arguments_sha256"},
                "Invalid effect binding.",
            )
            identifier(t.action["tool"])
            string(t.action["target"], "target reference", 240)
            require(
                isinstance(t.action["arguments_sha256"], str)
                and re.fullmatch("[0-9a-f]{64}", t.action["arguments_sha256"]),
                "Supply a SHA-256 of the host's canonical arguments.",
            )
        for name in ("objective", "description"):
            if getattr(t, name) != "":
                string(getattr(t, name), name)
        for name in ("criteria", "inputs", "needs", "optional", "permissions"):
            strings(getattr(t, name), name, name in {"needs", "optional", "permissions"})
        require(t.criteria and len(t.criteria) <= 16, "Supply 1–16 acceptance criteria.")
        require(not set(t.needs).intersection(t.optional), "Conflicting dependency policies.")
        require(type(t.when) is dict, "Invalid branch.")
        if t.when:
            require(set(t.when) == {"task", "equals"}, "Invalid branch condition.")
            identifier(t.when["task"])
            string(t.when["equals"], "outcome", 128)
        integer(t.minutes, 1, 525600, "effort estimate")
        integer(t.priority, 1, 5, "priority")
        for key in ("importance", "impact", "risk"):
            integer(getattr(t, key), 0, 10, key)
        integer(t.attempts, 1, 5, "attempt limit")
        integer(t.timeout_seconds, 1, 86400, "lease")
        if t.weight is not None:
            integer(t.weight, 1, 100000, "progress weight")
        for name in ("resources", "costs"):
            units(getattr(t, name), name)
        for dt in (t.deadline, t.earliest):
            if dt is not None:
                stamp(dt)
        return t

    @property
    def predecessors(self):
        return sorted(set(self.needs + self.optional + ([self.when["task"]] if self.when else [])))

    @property
    def demand(self):
        return self.resources | {"slots": max(1, self.resources.get("slots", 1))}

    @property
    def grants(self):
        return set(self.permissions) | {OPERATIONS[self.operation]}


@dataclass
class Workflow:
    id: str
    objective: str
    tasks: list[Task]
    name: str = ""
    version: int = 1
    scope: str = ""
    timezone: str = "UTC"
    capacities: dict = field(default_factory=lambda: {"slots": 1})
    budgets: dict = field(default_factory=dict)
    weights: dict = field(default_factory=dict)
    windows: list = field(default_factory=list)
    milestones: dict = field(default_factory=dict)
    requirements: list = field(default_factory=list)
    risks: list = field(default_factory=list)
    completion_criteria: list = field(default_factory=list)
    inputs: dict = field(default_factory=dict)
    outputs: dict = field(default_factory=dict)
    entry_tasks: list = field(default_factory=list)

    @classmethod
    def parse(cls, raw):
        require(len(json.dumps(raw, allow_nan=False)) <= 512000, "Workflow exceeds 512 KB.")
        w = construct(cls, raw)
        identifier(w.id)
        string(w.objective, "objective", 8000)
        for val in (w.name, w.scope):
            if val != "":
                string(val, "project metadata", 8000)
        integer(w.version, 1, 100000, "revision")
        string(w.timezone, "timezone", 128)
        if w.timezone != "UTC":
            try:
                ZoneInfo(w.timezone)
            except KeyError as exc:
                raise ValueError("Unknown time zone or missing IANA tzdata.") from exc
        require(type(w.tasks) is list and 1 <= len(w.tasks) <= 128, "Supply 1–128 tasks.")
        w.tasks = [Task.parse(t) for t in w.tasks]
        ids = set(w.by_id)
        require(len(ids) == len(w.tasks), "Duplicate task ID.")
        units(w.capacities, "resource capacities")
        integer(w.capacities.get("slots"), 1, 128, "concurrency")
        units(w.budgets, "budget")
        units(w.weights, "priority weight", 100)
        require(
            set(w.weights) <= {"importance", "impact", "risk", "urgency", "downstream", "effort"},
            "Unknown priority weight.",
        )
        for t in w.tasks:
            require(set(t.predecessors) <= ids, "Missing dependency.")
            require(
                all(v <= w.capacities.get(k, 0) for k, v in t.demand.items()),
                "Task exceeds declared capacity.",
            )
            require(
                all(v <= w.budgets.get(k, 0) for k, v in t.costs.items()),
                "Task exceeds declared budget.",
            )
        w.order()
        strings(w.entry_tasks, "entry tasks", True)
        if w.entry_tasks:
            require(
                set(w.entry_tasks) == {t.id for t in w.tasks if not t.predecessors},
                "Unreachable or invalid entry task.",
            )
        require(type(w.milestones) is dict and len(w.milestones) <= 64, "Invalid milestones.")
        for name, members in w.milestones.items():
            string(name, "milestone")
            require(
                strings(members, "milestone tasks", True) and set(members) <= ids,
                "Unknown or empty milestone.",
            )
        for name in ("requirements", "completion_criteria", "risks"):
            strings(getattr(w, name), name)
        for schema in (w.inputs, w.outputs):
            require(
                type(schema) is dict
                and len(schema) <= 32
                and all(
                    valid_id(k) and v in ("text", "reference", "number", "object")
                    for k, v in schema.items()
                ),
                "Invalid artifact schema.",
            )
        availability_windows(w.windows)
        return w

    @property
    def by_id(self):
        return {t.id: t for t in self.tasks}

    def order(self):
        graph = {t.id: t.predecessors for t in sorted(self.tasks, key=lambda t: t.id)}
        try:
            return list(TopologicalSorter(graph).static_order())
        except CycleError as exc:
            raise WorkflowError("Circular dependencies: " + " -> ".join(exc.args[1])[:500]) from exc

    def document(self):
        return asdict(self)
