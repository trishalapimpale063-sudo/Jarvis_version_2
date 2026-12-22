"""actions/long_task.py — the `long_task` tool: a big goal broken into small parts and done one by one (core/long_task.py).

Voice cannot wait minutes for one tool call, so the voice route starts the work in the background and answers at once;
progress goes to the activity log, the full report into the chat, and a short spoken summary at the end (none in silent
mode). Typed chat runs it in core/brain.py instead, with progress in the chat.
"""
from __future__ import annotations

import threading


def long_task(parameters=None, player=None, speak=None, **_):
    from core import long_task as lt
    p = parameters or {}
    action = str(p.get("action") or "start").strip().lower()
    if action not in ("start", "resume", "status", "cancel"):
        action = "start"
    goal = " ".join(str(p.get("goal") or "").split())[:4000]
    if action == "start" and len(goal.split()) < 3:
        return "What is the long task? Tell me the whole goal in one go."
    if action in ("status", "cancel"):
        return lt.handle(action, goal, [])
    from core.tool_bus import BUS
    decls = BUS.declarations(exclude=lt.EXCLUDE)

    def log(text):
        if player is not None and hasattr(player, "write_log"):
            player.write_log("SYS: " + text)

    def work():
        from core.operation_guard import interruptible
        cancel = threading.Event()
        with interruptible(cancel):
            text = lt.handle(action, goal, decls, cancel=cancel, progress=log)
        if player is not None and hasattr(player, "ui_event"):
            player.ui_event({"kind": "project_notice", "text": text})
        if speak is not None:
            first = text.split("\n", 1)[0].replace("**", "")
            speak("[TOOL_RESULT] The long task finished. Tell the user in one or two short sentences, in their "
                  f"language: {first}. The full report is in the chat.")
    threading.Thread(target=work, daemon=True, name="long-task").start()
    return ("Working on it: I'm breaking it into small parts and will do them one by one. Progress shows in the "
            "activity log, the full report comes into the chat, and I'll tell you when it's done.")


TOOL = {
    "name": "long_task",
    "description": ("Runs a long or multi-part task: breaks the user's goal into small parts, checks the plan, and "
                    "does the parts one by one with the computer tools, verifying each. Use when the user says it is "
                    "a long task, a big task, a long-term task, asks to break something into steps or parts, or gives "
                    "a goal that needs many separate actions across apps. action='resume' to continue the last one, "
                    "'status' for progress, 'cancel' to stop it. Pass the goal in the user's own words."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "goal": {"type": "STRING", "description": "The whole goal, in the user's words"},
            "action": {"type": "STRING", "description": "start (default), resume, status or cancel"},
        },
    },
    "handler": long_task,
}
