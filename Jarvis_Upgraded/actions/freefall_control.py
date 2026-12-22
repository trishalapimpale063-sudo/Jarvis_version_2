"""JARVIS shortcut for the existing Freefall cursor app."""
from core.freefall_agent import AGENT, command


def freefall(parameters=None, **_):
    from core.safety import turn
    user = turn.current()
    action = str((parameters or {}).get("action", "")).lower()
    if action == "start":
        from core.assistant_identity import current_name, normalize_address
        if not user or command(normalize_address(user.text, current_name())) != ("start", ""):
            return "To open the Freefall cursor, say “initialize my free fall”."
    return AGENT.control(action)


TOOL = {
    "name": "freefall",
    "description": ("Launch the user's Windows Freefall cursor app only on explicit request. "
                    "The app handles its own voice and tasks. Stop opens the app's Quit menu."),
    "parameters": {
        "type": "OBJECT",
        "properties": {"action": {"type": "STRING", "enum": ["start", "stop", "status"]}},
        "required": ["action"],
    },
    "handler": freefall,
}
