"""core/silent.py — Silent mode (17 Dec 2026): JARVIS keeps listening and carries out what you say, without speaking.

"Please be silent and work as I say" turns it on, by voice or typed; "you can talk again" turns it off. While it is
on, the live voice model's audio is dropped before it reaches the speakers (main.py), spoken summaries of written
answers and offline speech are skipped, and replies still appear as text in the chat and log. Nothing is saved: a
restart starts with the voice on, so JARVIS can never be silent without the owner knowing why.
"""
from __future__ import annotations

import re
import threading
import time

_lock = threading.Lock()
_on = False
_since = 0.0
_listeners: list = []

# Checked before ON: "turn off silent mode" contains "silent mode".
OFF = re.compile(
    r"\b(?:(?:you\s+(?:can|may)\s+|please\s+|now\s+)?(?:talk|speak)\s+(?:again|normally|out\s+loud\s+again|to\s+me\s+again)"
    r"|silent\s+mode\s+(?:off|disabled?)"
    r"|(?:turn|switch)\s+(?:off|of)\s+(?:the\s+)?silent\s+mode"
    r"|(?:end|exit|stop|leave|disable|cancel|quit)\s+(?:the\s+)?silent\s+mode"
    r"|(?:stop|no\s+more)\s+being\s+(?:silent|quiet)"
    r"|unmute\s+your\s+voice|voice\s+replies\s+on)\b", re.I)
ON = re.compile(
    r"\b(?:(?:be|stay|keep|go|remain)\s+(?:silent|quiet)(?!\s+(?:about|on)\b)"
    r"|(?:turn\s+on|switch\s+(?:on|to)|start|enable|activate|enter|go\s+into|use)\s+(?:the\s+)?silent\s+mode"
    r"|silent\s+mode(?:\s+(?:on|please|now))?\s*[.!]*$"
    r"|(?:stop|no)\s+(?:talking|speaking)\s*(?:,\s*|and\s+|just\s+)(?:just\s+)?(?:work|do|execute|listen|carry)"
    r"|(?:work|do\s+it|do\s+this|do\s+them|execute(?:\s+them)?)\s+(?:silently|quietly|without\s+(?:talking|speaking))"
    r"|(?:do\s+not|don'?t)\s+(?:talk|speak)(?:\s+(?:to\s+me|anymore|any\s+more|out\s+loud|back))?\s*(?:[,.!]|and\b|just\b|$)"
    r"|chup\s+(?:raho|ho\s+jao|rahna|rehna)|khamosh\s+(?:raho|rahna))", re.I)


def active() -> bool:
    return _on


def since() -> float:
    return _since


def command(text: str):
    """True for a request to go silent, False for one to talk again, None for anything else."""
    t = " ".join((text or "").split())
    if t.casefold().rstrip(" .!?") in ("stop speaking", "stay quiet", "silent mode"):
        return True
    if not t or len(t) > 240:
        return None
    if OFF.search(t):
        return False
    if ON.search(t):
        return True
    return None


def subscribe(fn) -> None:
    """fn(on: bool, source: str) after every change. Called on the thread that made the change."""
    with _lock:
        if fn not in _listeners:
            _listeners.append(fn)


def unsubscribe(fn) -> None:
    with _lock:
        if fn in _listeners:
            _listeners.remove(fn)


def set_silent(on: bool, source: str = "") -> bool:
    """Switch silent mode; True when this changed it."""
    global _on, _since
    with _lock:
        if _on == bool(on):
            return False
        _on, _since = bool(on), time.monotonic()
        listeners = list(_listeners)
    for fn in listeners:
        try:
            fn(bool(on), source)
        except Exception as exc:
            print(f"[Silent] listener failed: {type(exc).__name__}: {exc}")
    return True


def reply(on: bool) -> str:
    if on:
        return ("Silent mode is on. I'll keep listening and do what you ask without speaking; my replies show here as "
                "text. Say “you can talk again” to turn my voice back on.")
    return "Silent mode is off. I'll speak my replies again."
