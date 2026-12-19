"""actions/freefall_control.py — the `freefall` tool: "initialize my free fall", "stop free fall", and tasks for it.

Freefall mode (core/freefall_agent.py) runs the real, unmodified Freefall agent from ./freefall on the whole desktop.
While it is on, JARVIS's own desktop tools hand every request to Freefall (core/tool_runtime.py), so the voice model may
call this tool or any desktop tool: the task always reaches Freefall in the owner's own words.
"""
from __future__ import annotations


def freefall(parameters=None, **_):
    """The reply text, carrying its own outcome (core/freefall_agent.Reply): "Freefall is on. Say what to do…" is a
    success, whatever words JARVIS's generic reading of tool text would flag."""
    from core.freefall_agent import result
    return result("freefall", _reply(parameters or {})).as_text()


def _reply(p: dict):
    from core.freefall_agent import AGENT
    action = str(p.get("action") or "start").strip().lower()
    if action in ("start", "on", "initialize", "initialise"):
        return AGENT.start()
    if action in ("stop", "off", "end"):
        return AGENT.stop()
    if action == "status":
        return AGENT.status()
    if action == "cancel":
        return AGENT.cancel_current()
    from core.safety import turn
    words = turn.current()
    own = words.text if words is not None and words.text.strip() else ""
    return AGENT.submit(own or str(p.get("task") or ""), words.source if words is not None else "tool")


TOOL = {
    "name": "freefall",
    "description": ("Freefall mode: the Freefall agent operates the whole desktop with the real mouse and keyboard. "
                    "action='start' when the user says 'initialize my free fall', 'start free fall' or 'free fall "
                    "mode'; 'stop' for 'stop free fall'; 'status' for what it is doing; 'cancel' to stop only the "
                    "current task; 'task' with the request, while Freefall is on, for anything to do on the computer "
                    "(several things in one request are fine). Read the returned sentence to the user."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "start, stop, status, cancel or task"},
            "task": {"type": "STRING", "description": "for action=task: the request, in the user's own words"},
        },
    },
    "handler": freefall,
}
