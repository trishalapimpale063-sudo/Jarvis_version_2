"""actions/silent_mode.py — the `silent_mode` tool: "please be silent and work as I say" (core/silent.py)."""
from __future__ import annotations


def silent_mode(parameters=None, **_):
    from core import silent
    action = str((parameters or {}).get("action") or "on").strip().lower()
    if action == "status":
        return "Silent mode is on." if silent.active() else "Silent mode is off."
    on = action not in ("off", "false", "stop", "disable")
    silent.set_silent(on, "chat" if (parameters or {}).get("source") == "chat" else "tool")
    return silent.reply(on)


TOOL = {
    "name": "silent_mode",
    "description": ("Turns silent mode on or off. With it on, JARVIS keeps listening and carries out every request "
                    "with tools but says nothing out loud; replies appear only as text. Call action='on' when the user "
                    "says 'be silent', 'please be silent and work as I say', 'stop talking', 'silent mode' or 'work "
                    "quietly'; action='off' for 'you can talk again', 'silent mode off' or 'speak again'. While silent "
                    "mode is on, do not talk: just call the tools the user asks for."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "on (default), off or status"},
            "source": {"type": "STRING", "description": "leave empty"},
        },
    },
    "handler": silent_mode,
}
