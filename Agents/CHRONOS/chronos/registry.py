"""Discoverable operations. Mutating repository APIs belong to the trusted host."""

from dataclasses import dataclass

from .schemas import Status, TaskError


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    fields: dict
    required: tuple = ()
    permission: str | None = None
    coverage: str = "tests.test_agent"
    output_keys: tuple = ()

    def describe(self):
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": {
                "type": "object",
                "properties": {k: {"type": v} for k, v in self.fields.items()},
                "required": list(self.required),
                "additionalProperties": False,
            },
            "output_schema": {"type": "object", "required": list(self.output_keys)},
            "required_permissions": [self.permission] if self.permission else [],
            "side_effect": "provider_request" if self.name == "model_consult" else "read_or_proposal",
            "limits": "128 workflow nodes, 100 KB request envelope",
            "timeout": "request deadline, maximum 3600 seconds",
            "cancellation": "Observe trusted cancellation before returning a result.",
            "error_handling": "Structured protocol status and errors.",
            "verification": "Validated inputs and mode-specific result keys.",
            "test_coverage": self.coverage,
        }

    def validate(self, data):
        types = {"object": dict, "string": str, "array": list, "integer": int, "boolean": bool}
        if (
            set(data) - set(self.fields)
            or set(self.required) - set(data)
            or any(type(v) is not types[self.fields[k]] for k, v in data.items())
        ):
            raise ValueError("Invalid input fields for " + self.name + ".")


PLAN = {"template": "string", "workflow": "object", "use_model": "boolean"}
W = {"workflow": "object"}
TIMELINE = W | {"start": "string", "outcomes": "object", "busy": "array", "available_windows": "array"}
P = {"project_id": "string"}


def tool(name, description, fields, keys, required=(), perm=None, coverage="tests.test_agent"):
    return Tool(name, description, fields, required, perm, coverage, tuple(keys.split()))


TOOLS = {
    t.name: t
    for t in [
        tool(
            "project", "Decompose an objective into a proposed project.", PLAN, "workflow delegations"
        ),
        tool("quick", "Organize one deliverable.", PLAN, "workflow delegations"),
        tool("coordinate", "Prepare specialist handoffs for JARVIS.", PLAN, "workflow delegations"),
        tool(
            "workflow",
            "Validate the declarative graph and dependency policy.",
            W,
            "order",
            ("workflow",),
        ),
        tool(
            "critical-path",
            "Calculate precedence-only timing and slack.",
            W,
            "tasks duration",
            ("workflow",),
        ),
        tool(
            "schedule",
            "Allocate resources within available windows.",
            TIMELINE,
            "tasks unscheduled",
            ("workflow", "start"),
        ),
        tool(
            "simulate",
            "Build a hypothetical timeline on the supplied clock.",
            TIMELINE,
            "events basis",
            ("workflow", "start"),
        ),
        tool(
            "priority",
            "Rank eligible work using explicit preferences.",
            W | {"start": "string"} | {"use_model": "boolean"},
            "ranking",
            ("workflow", "start"),
        ),
        tool(
            "conflicts",
            "Compare an interval with supplied commitments.",
            {"start": "string", "finish": "string", "busy": "array"},
            "conflicts",
            ("start", "finish", "busy"),
        ),
        tool(
            "recurrence",
            "Calculate the next calendar occurrence.",
            {k: "string" for k in ("original", "timezone", "rule", "after")},
            "next",
            ("original", "timezone", "rule", "after"),
        ),
        tool(
            "availability",
            "Find free time in an authorized calendar.",
            {k: "string" for k in ("calendar_id", "start", "finish")},
            "calendar_id available_windows",
            ("calendar_id", "start", "finish"),
            "calendar_read",
            "tests.test_delivery",
        ),
        tool(
            "reminder",
            "Validate a local reminder proposal.",
            {"reminder": "object"},
            "reminder status",
            ("reminder",),
        ),
        tool(
            "status",
            "Inspect task states and completion evidence.",
            P,
            "phase tasks",
            ("project_id",),
            "project_read",
        ),
        tool(
            "audit",
            "Analyze measured durations, retries and bottlenecks.",
            P | {"use_model": "boolean"},
            "reported_usage recommendations",
            ("project_id",),
            "project_read",
        ),
        tool(
            "report",
            "Summarize verified deliverables and outstanding tasks.",
            P,
            "verified_deliverables",
            ("project_id",),
            "project_read",
        ),
        tool(
            "recovery",
            "Inspect outstanding attempts and the latest checkpoint.",
            P | {"use_model": "boolean"},
            "state checkpoint",
            ("project_id",),
            "project_read",
        ),
        tool(
            "briefing",
            "Summarize upcoming deadlines and current blockers.",
            P | {"period": "string"} | {"use_model": "boolean"},
            "deadlines",
            ("project_id",),
            "project_read",
        ),
        tool(
            "events",
            "Page through persisted workflow events.",
            P | {"after": "integer", "limit": "integer"},
            "events",
            ("project_id",),
            "project_read",
        ),
        tool(
            "knowledge",
            "Find an original operational method note.",
            {"topic": "string"},
            "references",
            ("topic",),
        ),
        tool(
            "risks",
            "Assess supplied scope, deadlines, resources and contingencies.",
            W | {"start": "string"},
            "risks",
            ("workflow", "start"),
        ),
        tool(
            "recurring-tasks",
            "Expand a bounded recurring workflow proposal.",
            W | {k: "string" for k in ("first", "timezone", "rule", "through")} | {"limit": "integer"},
            "workflows",
            ("workflow", "first", "timezone", "rule", "through"),
        ),
        tool(
            "study",
            "Place study blocks and breaks inside available intervals.",
            {"topic": "string", "windows": "array", "minutes": "integer", "rest": "integer"},
            "blocks break_minutes",
            ("topic", "windows"),
        ),
        tool(
            "service",
            "Prepare a scoped service operation proposal.",
            {k: "string" for k in ("service", "operation", "target", "objective")},
            "effect status",
            ("service", "operation", "target", "objective"),
        ),
        tool(
            "model_consult",
            "Request structured decomposition from the injected provider.",
            {},
            "tasks",
            perm="model_use",
        ),
    ]
}


def authorize(name, req, ctx):
    perm = TOOLS[name].permission
    if (
        name not in req.allowed_tools
        or name not in getattr(ctx, "allowed_tools", ())
        or (perm and perm not in getattr(ctx, "permissions", ()))
    ):
        raise TaskError(
            "permission_denied", "The task and trusted host must grant this capability.", Status.BLOCKED
        )
