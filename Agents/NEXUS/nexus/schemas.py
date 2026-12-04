"""JARVIS protocol 1.0 wire envelope and trusted host capabilities.

Field names, order, defaults, limits and status values mirror the ATLAS reference
implementation (D:\\ALTAS\\atlas\\schemas.py), which TITAN, FORGE and ORACLE also mirror.
No separate SHARED_CONTRACT distribution exists. tests/test_contract.py imports the
references read-only and fails if NEXUS drifts from them. Host authority (grants,
memory, model selection) never travels on the wire.
"""

import asyncio
import dataclasses
import json
import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import date
from enum import StrEnum
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .memory import ScopedMemory

AGENT_ID = "nexus"
PROTOCOL_VERSION = "1.0"


class Status(StrEnum):
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"
    BLOCKED = "blocked"
    NEEDS_CLARIFICATION = "needs_clarification"


class TaskError(Exception):
    def __init__(self, code: str, message: str, status: Status = Status.NEEDS_CLARIFICATION):
        super().__init__(message)
        self.code, self.status = code, status


def strict_json(raw: str | bytes) -> Any:
    """Parse JSON rejecting duplicate keys and NaN/Infinity, as ATLAS does."""

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result = dict(items)
        if len(result) != len(items):
            raise ValueError("Duplicate JSON field.")
        return result

    def invalid(value: str) -> Any:
        raise ValueError("Non-finite JSON number.")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


def valid_id(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9][\w.:-]{0,95}", value, re.ASCII))


@dataclass
class TaskRequest:
    protocol_version: str
    task_id: str
    agent_id: str
    query: str
    objective: str
    context: dict = field(default_factory=dict)
    constraints: list[str] = field(default_factory=list)
    allowed_tools: list[str] = field(default_factory=list)
    deadline_seconds: float = 60
    max_model_calls: int = 5
    max_output_tokens: int = 4000

    @classmethod
    def parse(cls, raw: Any) -> "TaskRequest":
        try:
            if dataclasses.is_dataclass(raw) and not isinstance(raw, type):
                raw = asdict(raw)  # also accepts another specialist's TaskRequest dataclass
            if not isinstance(raw, dict) or len(json.dumps(raw, allow_nan=False)) > 100_000:
                raise ValueError
            # Copy into JSON primitives, isolating mutable input from a running task.
            req = cls(**strict_json(json.dumps(raw, allow_nan=False)))
            if req.protocol_version != PROTOCOL_VERSION:
                raise TaskError("protocol_version", "Expected protocol version 1.0.", Status.FAILED)
            if req.agent_id != AGENT_ID or not valid_id(req.task_id):
                raise ValueError
            for s in (req.query, req.objective):
                if not isinstance(s, str) or not s.strip() or len(s) > 8000:
                    raise ValueError
            if type(req.context) is not dict:
                raise ValueError
            for seq in (req.constraints, req.allowed_tools):
                if (
                    type(seq) is not list
                    or len(seq) > 64
                    or not all(isinstance(s, str) and 0 < len(s) <= 256 for s in seq)
                ):
                    raise ValueError
            if not all(valid_id(t) for t in req.allowed_tools):
                raise ValueError
            if type(req.deadline_seconds) not in (int, float) or not 0 < req.deadline_seconds <= 3600:
                raise ValueError
            if type(req.max_model_calls) is not int or not 0 <= req.max_model_calls <= 100:
                raise ValueError
            if type(req.max_output_tokens) is not int or not 0 <= req.max_output_tokens <= 65536:
                raise ValueError
            return req
        except (TypeError, ValueError, RecursionError, OverflowError) as exc:
            raise TaskError(
                "invalid_request",
                "Malformed NEXUS v1 request. Check required fields, types and limits.",
                Status.FAILED,
            ) from exc


@dataclass(frozen=True)
class ExecutionContext:
    """Created by the trusted caller (JARVIS or the local CLI) after user authorization.

    Every ATLAS field is present with the same default, so one host builder serves all
    specialists. NEXUS adds two host-side fields that never travel on the wire:
    ``reasoning_model`` (a stronger model used for deep mode only when the host also
    grants the ``deep_reasoning`` permission) and ``max_review_rounds`` (the bounded
    critical-review limit).
    """

    allowed_tools: frozenset[str] = frozenset()
    permissions: frozenset[str] = frozenset()
    files: Mapping[str, bytes] = field(default_factory=dict)
    lookup: Callable[[str], Awaitable[list[dict]]] | None = None
    approved_publishers: Mapping[str, str] = field(default_factory=dict)
    today: date = field(default_factory=date.today)
    max_age_days: int = 120
    cancel: asyncio.Event | None = None
    model: str | None = None
    model_timeout: float = 15
    retry_limit: int = 1
    memory: "ScopedMemory | None" = None
    approved_memory_ids: frozenset[str] = frozenset()
    reasoning_model: str | None = None
    max_review_rounds: int = 2
    admit_tool: object | None = None  # Optional trusted host budget callback.

    @classmethod
    def adopt(cls, host: object) -> "ExecutionContext":
        """Accept a NEXUS context or another specialist's ExecutionContext dataclass.

        Plain dicts are refused: a dict could have been deserialized from wire data,
        and host grants must come from trusted code.
        """
        if isinstance(host, cls):
            return host
        if dataclasses.is_dataclass(host) and not isinstance(host, type) and type(host).__name__ == "ExecutionContext":
            names = {f.name for f in dataclasses.fields(cls)}
            return cls(**{f.name: getattr(host, f.name) for f in dataclasses.fields(host) if f.name in names})
        raise TaskError("host_context", "A trusted ExecutionContext is required.", Status.BLOCKED)


def default_usage() -> dict:
    return {
        "model_calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "usage_reported_calls": 0,
        "tools": [],
    }


@dataclass
class AgentResult:
    task_id: str
    protocol_version: str = PROTOCOL_VERSION
    agent_id: str = AGENT_ID
    status: Status = Status.FAILED
    summary: str = ""
    findings: list[dict] = field(default_factory=list)
    calculations: list[dict] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    verification: list[dict] = field(default_factory=list)
    suggested_next_steps: list[dict] = field(default_factory=list)
    requires_confirmation: bool = False
    usage: dict = field(default_factory=default_usage)
    errors: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)
