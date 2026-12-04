"""Canonical specialist adapter. No wire action can grant repository or dispatch authority."""

import asyncio
import dataclasses
import json
import sqlite3
import time
from importlib.resources import files

from .consult import ProviderUnavailable, consult, observation_review
from .integrations import host_plan, service_proposal
from .operations import recurring_projects, risk_register, study_blocks
from .planning import delegation, propose
from .productivity import Reminder, briefing, calendar_availability
from .projects import dashboard
from .registry import TOOLS, authorize
from .scheduling import (
    conflicts,
    critical_path,
    downstream,
    next_occurrence,
    priority,
    schedule,
)
from .schemas import AgentResult, ExecutionContext, Status, TaskError, TaskRequest
from .workflow import Workflow, WorkflowError, require, safe_text, stamp


def knowledge(topic):
    terms = set(topic.lower().split())
    notes = json.loads(files("chronos").joinpath("knowledge.json").read_text(encoding="utf8"))
    matches = [(len(terms.intersection(n["topics"])), n) for n in notes]
    return [n for score, n in sorted(matches, key=lambda p: -p[0]) if score][:8]


def route(req):
    if "mode" in req.context:
        return req.context["mode"]
    if "workflow" in req.context:
        return "schedule" if "start" in req.context else "workflow"
    if "reminder" in req.context:
        return "reminder"
    if "calendar_id" in req.context:
        return "availability"
    if "project_id" in req.context:
        return "status"
    return "project"


def authorize_model(req, ctx, result):
    authorize("model_consult", req, ctx)
    if any(
        any(s in c.lower() for s in ("offline", "no network", "no external", "no model"))
        for c in req.constraints
    ):
        raise TaskError(
            "constraint_conflict",
            "Model access conflicts with a task constraint.",
            Status.BLOCKED,
        )
    if getattr(ctx, "admit_tool", None):
        ctx.admit_tool("model_consult")
    result.usage["tools"].append("model_consult")


async def operate(mode, d, req, ctx, gateway, result):
    if mode in {"project", "coordinate", "quick"}:
        if d.get("use_model"):
            require("workflow" not in d and "template" not in d, "Choose one planning input.")
            try:
                w = await consult(req, ctx, gateway, result)
            except (TaskError, asyncio.CancelledError):
                raise
            except (
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
                IndexError,
                RecursionError,
                OverflowError,
                ProviderUnavailable,
                TimeoutError,
            ):
                result.status = Status.PARTIAL
                result.limitations.append(
                    "The model plan was unavailable or invalid. The returned proposal uses a local template."
                )
                w = propose(req.objective, req.task_id, constraints=req.constraints)
        elif "workflow" in d:
            w = Workflow.parse(d["workflow"])
        else:
            w = propose(
                req.objective,
                req.task_id,
                d.get("template", "quick" if mode == "quick" else None),
                req.constraints,
            )
        handoffs = delegation(w, getattr(ctx, "delegation_chain", ()))
        for h in handoffs:
            if h["dispatch"] == "jarvis_proposal":
                result.suggested_next_steps.append(
                    {
                        "type": "delegation_suggestion",
                        "agent_id": h["agent_id"],
                        "objective": h["objective"],
                    }
                )
        result.assumptions.extend(w.risks)
        return {
            "basis": "proposal",
            "workflow": w.document(),
            "delegations": handoffs,
            "host_plan": host_plan(w),
        }
    if "workflow" in d:
        w = Workflow.parse(d["workflow"])
        if mode == "risks":
            return {"risks": risk_register(w, d["start"])}
        if mode == "recurring-tasks":
            return {
                "workflows": [
                    p.document()
                    for p in recurring_projects(w, **{k: v for k, v in d.items() if k != "workflow"})
                ]
            }
        if mode == "workflow":
            return {"order": w.order(), "milestones": w.milestones, "valid": True}
        if mode == "critical-path":
            return critical_path(w)
        if mode == "priority":
            _, desc = downstream(w)
            ranks = sorted(w.tasks, key=lambda t: priority(t, w, stamp(d["start"]), len(desc[t.id])))
            return {
                "ranking": [
                    {"task": t.id, "priority": t.priority, "downstream": len(desc[t.id])} for t in ranks
                ]
            }
        timeline = schedule(
            w,
            d["start"],
            d.get("outcomes"),
            busy=d.get("busy"),
            available_windows=d.get("available_windows"),
        )
        if mode == "schedule":
            return timeline
        events = [
            {"task": k, "at": row[field], "kind": "simulated_" + field}
            for k, row in timeline["tasks"].items()
            for field in ("start", "finish")
        ]
        return {
            "basis": "simulation",
            "events": sorted(events, key=lambda e: (e["at"], e["kind"], e["task"])),
            "schedule": timeline,
            "external_actions": 0,
        }
    if mode == "conflicts":
        return {"conflicts": conflicts(**d)}
    if mode == "recurrence":
        return {"next": next_occurrence(**d)}
    if mode == "availability":
        reader = getattr(ctx, "calendar_reader", None)
        ids = getattr(ctx, "calendar_ids", ())
        if reader is None or d["calendar_id"] not in ids:
            raise TaskError("scope", "Calendar access requires a scoped reader.", Status.BLOCKED)
        try:
            return await asyncio.to_thread(calendar_availability, reader, **d, approved_ids=ids)
        except (ConnectionError, OSError) as exc:
            raise TaskError(
                "calendar_unavailable", "Calendar reader unavailable.", Status.FAILED
            ) from exc
    if mode == "reminder":
        item = Reminder(**d["reminder"])
        item.validate()
        return {"reminder": dataclasses.asdict(item), "status": "proposed"}
    if mode == "service":
        return service_proposal(**d)
    if mode == "study":
        return study_blocks(**d)
    if mode == "knowledge":
        return {"references": knowledge(d["topic"])}
    p = d["project_id"]
    repo = getattr(ctx, "repository", None)
    if repo is None or p not in getattr(ctx, "project_ids", ()):
        raise TaskError(
            "scope", "Project access requires a trusted, scoped repository.", Status.BLOCKED
        )
    if mode == "recovery":
        return {"state": repo.inspect(p), "checkpoint": repo.last_checkpoint(p)}
    if mode == "briefing":
        return briefing(repo, p, d.get("period", "daily"))
    if mode == "events":
        return {"events": repo.events(p, d.get("after", 0), d.get("limit", 250))}
    return dashboard(repo, p)


async def execute_task(request, context=None, gateway=None) -> AgentResult:
    begin = time.monotonic()
    result = AgentResult("invalid-task")
    try:
        req = TaskRequest.parse(
            dataclasses.asdict(request) if dataclasses.is_dataclass(request) else request
        )
        safe_text(req.task_id)
        result.task_id = req.task_id
        ctx = context if context is not None else ExecutionContext()
        mode = route(req)
        require(
            isinstance(mode, str) and mode in TOOLS and mode != "model_consult",
            "Unknown operations mode.",
        )
        authorize(mode, req, ctx)
        data = {k: v for k, v in req.context.items() if k != "mode"}
        TOOLS[mode].validate(data)
        if data.get("use_model"):
            authorize_model(req, ctx, result)
        cancel = getattr(ctx, "cancel", None)
        if cancel is not None and cancel.is_set():
            raise TaskError("cancelled", "Cancelled by host.", Status.CANCELLED)
        result.status = Status.COMPLETED
        if getattr(ctx, "admit_tool", None):
            ctx.admit_tool(mode)
        result.usage["tools"].append(mode)
        async with asyncio.timeout(req.deadline_seconds):
            payload = await operate(mode, data, req, ctx, gateway, result)
            if data.get("use_model") and mode in {"priority", "briefing", "audit", "recovery"}:
                try:
                    payload["selected_observations"] = await observation_review(
                        req, ctx, gateway, result, mode, payload
                    )
                except (
                    ProviderUnavailable,
                    ValueError,
                    TimeoutError,
                    TypeError,
                    KeyError,
                    AttributeError,
                    IndexError,
                ):
                    result.status = Status.PARTIAL
                    result.limitations.append(
                        "Model review was unavailable. The measured observations are available."
                    )
        if cancel is not None and cancel.is_set():
            raise TaskError("cancelled", "Cancelled by host.", Status.CANCELLED)
        if time.monotonic() - begin > req.deadline_seconds:
            raise TimeoutError()
        require(set(TOOLS[mode].output_keys) <= set(payload), "Incomplete tool result.")
        actual = TOOLS[mode].permission in {"project_read", "calendar_read"}
        result.summary = {
            "project": "Project proposal prepared.",
            "quick": "Task proposal prepared.",
            "coordinate": "Specialist handoffs proposed.",
            "simulate": "Simulated timeline calculated.",
            "schedule": "Resource-aware schedule calculated.",
        }.get(mode, TOOLS[mode].description.rstrip(".") + " — complete.")
        if result.status == Status.PARTIAL:
            result.summary += " Deterministic result returned."
        result.sources.append(
            {
                "id": "input",
                "name": "Scoped calendar"
                if mode == "availability"
                else "Scoped repository"
                if actual
                else "Operations request",
                "date": None,
                "url": None,
                "kind": "runtime_state" if actual else "task_input",
                "limitation": "Limited to the supplied scope.",
            }
        )
        result.findings.append({"text": result.summary, "source_ids": ["input"]})
        result.calculations.append(
            {
                "name": mode,
                "value": "1",
                "unit": "report",
                "formula": TOOLS[mode].description,
                "inputs": payload,
                "basis": "actual" if actual else "hypothetical",
                "source_ids": ["input"],
            }
        )
        result.verification.append(
            {
                "check": "structured_result",
                "status": "passed",
                "detail": "Checked the mode result and required fields.",
            }
        )
        result.requires_confirmation = (
            mode == "reminder"
            or payload.get("requires_confirmation", False)
            or bool(payload.get("workflow"))
        )
    except asyncio.CancelledError:
        result.status = Status.CANCELLED
        result.summary = "Task cancelled."
    except sqlite3.Error:
        result.status = Status.FAILED
        result.summary = "The operations database could not complete the requested read."
        result.errors.append({"code": "storage_error", "message": result.summary})
    except (
        TaskError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
        RecursionError,
        TimeoutError,
    ) as exc:
        if isinstance(exc, TaskError):
            code, status, msg = exc.code, exc.status, str(exc)
        elif isinstance(exc, WorkflowError):
            code, status, msg = "invalid_workflow", Status.NEEDS_CLARIFICATION, str(exc)[:600]
        elif isinstance(exc, TimeoutError):
            code, status, msg = "deadline", Status.FAILED, "Task deadline exceeded."
        else:
            code, status, msg = (
                "invalid_input",
                Status.NEEDS_CLARIFICATION,
                "Check the mode, inputs and workflow constraints.",
            )
        result.status = status
        result.errors.append({"code": code, "message": msg})
        result.summary = msg
    return result
