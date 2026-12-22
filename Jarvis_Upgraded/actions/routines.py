"""
actions/routines.py — "every weekday at 8am, summarise my unread email", "list my routines", "pause the news one".

The model-facing door to core/routines. Creating a routine saves the user's request and schedule; nothing runs until it
is due. actions/manage_schedule.py still lists Windows reminders; this tool handles routines.
"""
from __future__ import annotations

from datetime import datetime

from core import routines
from core.routines.schedule import BadSchedule


def _fmt(ts) -> str:
    return datetime.fromtimestamp(ts).strftime("%a %d %b %H:%M") if ts else "-"


def routines_action(parameters: dict = None, response=None, player=None, session_memory=None) -> str:
    p = parameters or {}
    action = str(p.get("action") or "list").lower().strip()
    reg = routines.instance()
    if action == "create":
        try:
            r = reg.add(str(p.get("request") or ""), str(p.get("schedule") or ""), str(p.get("name") or ""))
        except BadSchedule as e:
            return f"Not created: {e}."
        return f"Routine created. {r.describe()}"
    if action == "list":
        items = reg.list()
        if not items:
            return "There are no routines yet."
        return "Routines:\n" + "\n".join(f"- [{r.id}] {r.describe()}" for r in items)
    r = reg.find(str(p.get("which") or ""))
    if r is None:
        return "I could not tell which routine you mean. Say its name or list them first."
    if action == "pause":
        reg.set_status(r.id, "paused")
        return f"Paused '{r.name}'."
    if action == "resume":
        reg.set_status(r.id, "active")
        return f"Resumed. {reg.find(r.id).describe()}"
    if action == "cancel":
        reg.remove(r.id)
        return f"Cancelled '{r.name}'. It will not run again."
    if action == "history":
        runs = reg.history(r.id)
        if not runs:
            return f"'{r.name}' has not run yet. Next run: {_fmt(r.next_run)}."
        return f"Last runs of '{r.name}':\n" + "\n".join(
            f"- {_fmt(s)} {'ok' if ok else 'FAILED'}: {(res or '')[:300]}" for s, f, ok, res in runs)
    if action == "run_now":
        ok, result = reg.run(r)
        return f"Ran '{r.name}' now ({'ok' if ok else 'failed'}): {result[:600]}"
    return f"Unknown action '{action}'. Use create, list, pause, resume, cancel, history or run_now."


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "routines",
    "description": ("Creates and manages routines: requests JARVIS carries out by itself on a schedule, such as "
                    "'every weekday at 8am summarise my unread email'. Use create only when the user asks for something "
                    "to happen repeatedly or later by itself. For a plain timed reminder use the reminder tool."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "create | list | pause | resume | cancel | history | run_now"},
            "request": {"type": "STRING", "description": "create: what JARVIS should do each time, in the user's words"},
            "schedule": {"type": "STRING", "description": "create: when, e.g. 'every weekday at 8am', 'daily 21:00', "
                                                          "'every monday at 9', 'every 2 hours', 'tomorrow at 9'"},
            "name": {"type": "STRING", "description": "create: a short name (optional)"},
            "which": {"type": "STRING", "description": "pause/resume/cancel/history/run_now: the routine's name or id"},
        },
        "required": ["action"],
    },
    "handler": routines_action,
}
