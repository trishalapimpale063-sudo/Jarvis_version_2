"""Single invocation CLI, with explicit modes for local state changes."""

import argparse
import asyncio
import json
import os
import platform
import sqlite3
import sys
from datetime import UTC, datetime
from importlib.resources import files
from pathlib import Path
from uuid import uuid4

from . import __version__, execute_task
from .consult import MockGateway
from .gateway import OpenAICompatibleGateway
from .planning import propose
from .productivity import (
    LocalCalendar,
    Reminder,
    deliver_to_inbox,
    inbox,
    reminder_control,
    reminders,
    save_reminder,
)
from .projects import markdown
from .registry import TOOLS
from .repository import Repository
from .schemas import ExecutionContext, strict_json
from .workflow import Workflow, require


def health():
    return {
        "agent": "chronos",
        "version": __version__,
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "protocol": "1.0",
        "planning_available": True,
        "persistent_workers": 0,
    }


LOCAL_MODES = {
    "create",
    "authorize",
    "pause",
    "resume",
    "cancel",
    "close",
    "checkpoint",
    "recover",
    "reminder-save",
    "reminder-edit",
    "reminder-control",
    "reminder-deliver",
    "reminder-inbox",
    "reminders",
}


def parser():
    p = argparse.ArgumentParser(prog="chronos")
    p.add_argument("--query")
    p.add_argument(
        "--mode",
        default="project",
        choices=sorted((set(TOOLS) - {"model_consult"}) | LOCAL_MODES),
    )
    p.add_argument("--input", type=Path)
    p.add_argument("--start", help="ISO 8601 instant with UTC offset")
    p.add_argument("--project-id", "--workflow-id", dest="project_id")
    p.add_argument("--db", type=Path, help="Explicit local SQLite path")
    p.add_argument(
        "--calendar-snapshot", type=Path, help="JSON mapping calendar IDs to approved event lists"
    )
    p.add_argument("--reminder-id", help="Reminder to control in the selected project")
    p.add_argument("--action", choices=("pause", "resume", "cancel", "snooze"))
    p.add_argument("--until", help="New due instant for a snoozed reminder")
    p.add_argument("--format", choices=["json", "markdown"], default="json")
    providers = p.add_mutually_exclusive_group()
    providers.add_argument("--mock", action="store_true")
    providers.add_argument(
        "--provider", action="store_true", help="Use the configured compatible endpoint"
    )
    p.add_argument("--allow-remote", action="store_true")
    for flag in ("health", "list-tools", "manifest", "diagnostics", "evaluate"):
        p.add_argument("--" + flag, action="store_true")
    return p


def provider(args):
    if args.mock:
        return MockGateway()
    if args.provider:
        require(
            os.getenv("CHRONOS_OPENAI_BASE_URL") and os.getenv("CHRONOS_OPENAI_MODEL"),
            "Set CHRONOS_OPENAI_BASE_URL and CHRONOS_OPENAI_MODEL.",
        )
        return OpenAICompatibleGateway(allow_remote=args.allow_remote)
    return None


def load_input(path):
    if not path:
        return {}
    with path.open("rb") as f:
        data = f.read(512001)
    require(len(data) <= 512000, "Input exceeds 512 KB.")
    raw = strict_json(data.decode("utf-8-sig"))
    require(type(raw) is dict, "Expected a JSON object.")
    return raw


async def run(args):
    if args.health:
        return health()
    if args.list_tools:
        return [v.describe() for v in TOOLS.values()]
    if args.manifest:
        return json.loads(files("chronos").joinpath("agent.json").read_text(encoding="utf8"))
    if args.evaluate:
        from .evaluation import evaluate

        return evaluate()
    model = provider(args)
    if args.diagnostics:
        if args.provider:
            return await model.diagnostics()
        return {"mode": "mock" if args.mock else "offline", "network_calls": 0, "model_required": False}
    mode = args.mode
    raw = load_input(args.input)
    project_id = args.project_id
    query = args.query or raw.get("objective") or f"Perform {mode} for the supplied scope"
    repo = None
    if mode in LOCAL_MODES or TOOLS[mode].permission == "project_read":
        require(args.db is not None, "Supply --db for local project state.")
        if mode not in {"create", "reminder-save"}:
            require(args.db.is_file(), "Database does not exist.")
        repo = Repository(args.db)
    if mode in LOCAL_MODES:
        if mode == "create":
            w = (
                Workflow.parse(raw)
                if "tasks" in raw
                else propose(
                    query, project_id or uuid4().hex, raw.get("template"), raw.get("constraints", [])
                )
            )
            repo.create(w)
            return {"project": w.id, "phase": repo.inspect(w.id)["phase"]}
        require(project_id, "Supply --project-id or --workflow-id.")
        if mode == "recover":
            return repo.recover(project_id)
        if mode == "checkpoint":
            return {"checkpoint": repo.checkpoint(project_id)}
        if mode == "reminders":
            return {"reminders": reminders(repo, project_id)}
        if mode == "reminder-deliver":
            return {"delivery": deliver_to_inbox(repo, project_id)}
        if mode == "reminder-inbox":
            return {"items": inbox(repo, project_id)}
        if mode in {"reminder-save", "reminder-edit"}:
            return {
                "saved": save_reminder(
                    repo,
                    project_id,
                    Reminder(**raw),
                    consent=True,
                    replace=mode == "reminder-edit",
                    create_if_missing=mode == "reminder-save",
                )
            }
        if mode == "reminder-control":
            require(args.reminder_id and args.action, "Supply --reminder-id and --action.")
            require((args.action == "snooze") == bool(args.until), "Supply --until only for snooze.")
            reminder_control(repo, project_id, args.reminder_id, args.action, args.until)
            return {"reminder_id": args.reminder_id, "action": args.action}
        repo.control(project_id, mode)
        return repo.inspect(project_id)
    data = dict(raw)
    constraints = []
    if mode in ("project", "quick", "coordinate"):
        if "tasks" in raw:
            data = {"workflow": raw}
        else:
            data.pop("objective", None)
            constraints = data.pop("constraints", [])
        if model and not ({"workflow", "template"} & data.keys()):
            data["use_model"] = True
    elif (
        mode in ("workflow", "critical-path", "schedule", "simulate", "priority", "risks")
        and "tasks" in raw
    ):
        data = {"workflow": raw}
    elif mode == "reminder" and "reminder" not in data:
        data = {"reminder": raw}
    if mode in ("schedule", "simulate", "priority", "risks"):
        data.setdefault("start", args.start or datetime.now(UTC).isoformat())
    if project_id and TOOLS[mode].permission == "project_read":
        data["project_id"] = project_id
    if model and mode in {"priority", "audit", "briefing", "recovery"}:
        data["use_model"] = True
    tools = [mode] + (["model_consult"] if model else [])
    calendars = {}
    if mode == "availability":
        require(args.calendar_snapshot, "Supply --calendar-snapshot for availability.")
        calendars = load_input(args.calendar_snapshot)
    ctx = ExecutionContext(
        frozenset(tools),
        frozenset({"model_use", "project_read"} | ({"calendar_read"} if calendars else set())),
        repository=repo,
        project_ids=frozenset([project_id]) if project_id else frozenset(),
        calendar_reader=LocalCalendar(calendars) if calendars else None,
        calendar_ids=frozenset(calendars),
    )
    req = {
        "protocol_version": "1.0",
        "task_id": project_id or uuid4().hex,
        "agent_id": "chronos",
        "query": query,
        "objective": query,
        "allowed_tools": tools,
        "constraints": constraints,
        "context": data | {"mode": mode},
    }
    return (await execute_task(req, ctx, model)).to_dict()


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        value = asyncio.run(run(args))
        if args.format == "markdown" and isinstance(value, dict):
            report = value["calculations"][0]["inputs"] if value.get("calculations") else value
            print(markdown(report))
        else:
            print(json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False))
        if isinstance(value, dict) and value.get("status") in {
            "failed",
            "blocked",
            "needs_clarification",
            "cancelled",
            "FAILED",
        }:
            return 1
        return 0
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        sqlite3.Error,
        OverflowError,
        RecursionError,
    ) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)[:400]}), file=sys.stderr)
        return 2
