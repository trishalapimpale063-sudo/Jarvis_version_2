"""
core/safety/turn.py — what the user said this turn, and whether something untrusted has spoken since.

JARVIS has one user at a time, so the state is process-wide (tool calls run on worker threads and executors, which do
not carry context variables). Brain.handle starts a typed turn; the voice session starts one when a new utterance
begins. A turn expires after TURN_TTL seconds, so a forgotten turn never sanctions anything later.

The taint idea comes from OpenJarvis (https://github.com/open-jarvis/OpenJarvis), src/openjarvis/security/taint.py,
Apache License 2.0 (see THIRD_PARTY_NOTICES.md); this is a simpler, turn-level version of it.
"""
from __future__ import annotations

import contextvars
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field

TURN_TTL = 15 * 60.0


@dataclass
class Turn:
    text: str
    source: str
    started: float = field(default_factory=time.monotonic)
    tainted: bool = False
    taint_reasons: list[str] = field(default_factory=list)


_lock = threading.Lock()
_turn: Turn | None = None
_trusted: contextvars.ContextVar[str] = contextvars.ContextVar("jarvis_safety_trusted", default="")


def note_user(text: str, source: str = "chat", new_turn: bool = True) -> None:
    """Record the user's own words. new_turn=False extends the current utterance (voice arrives in fragments)."""
    global _turn
    text = (text or "").strip()
    if not text:
        return
    with _lock:
        if new_turn or _turn is None:
            _turn = Turn(text=text, source=source)
        else:
            _turn.text = text
            _turn.started = time.monotonic()


def current() -> Turn | None:
    with _lock:
        if _turn is not None and time.monotonic() - _turn.started <= TURN_TTL:
            return _turn
        return None


def taint(reason: str) -> None:
    with _lock:
        if _turn is not None and time.monotonic() - _turn.started <= TURN_TTL:
            _turn.tainted = True
            if reason not in _turn.taint_reasons:
                _turn.taint_reasons.append(reason)


def end() -> None:
    global _turn
    with _lock:
        _turn = None


@contextmanager
def trusted(why: str):
    """Steps the user demonstrated or approved as a whole (learned desktop skills) are not re-judged as the model's."""
    token = _trusted.set(why or "trusted")
    try:
        yield
    finally:
        _trusted.reset(token)


def trusted_reason() -> str:
    return _trusted.get()
