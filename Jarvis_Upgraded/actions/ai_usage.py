"""
actions/ai_usage.py — "how are my AI models doing?", "which provider has been failing today?"

Reads core/traces.py: calls, failures and typical speed per provider and model. Nothing about what was asked.
"""
from __future__ import annotations

from core import traces


def ai_usage_action(parameters: dict = None, response=None, player=None, session_memory=None) -> str:
    p = parameters or {}
    try:
        hours = max(1.0, min(float(p.get("hours") or 24), 24 * 30))
    except (TypeError, ValueError):
        hours = 24.0
    return traces.report(hours)


TOOL = {
    "name": "ai_usage",
    "description": "Reports how JARVIS's AI models performed recently: calls, failures and typical answer time per "
                   "provider and model. No conversation content is stored or shown.",
    "parameters": {
        "type": "OBJECT",
        "properties": {"hours": {"type": "NUMBER", "description": "How far back to look (default 24)"}},
        "required": [],
    },
    "handler": ai_usage_action,
}
