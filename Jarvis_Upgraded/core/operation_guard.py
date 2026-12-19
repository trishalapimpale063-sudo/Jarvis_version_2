"""Serialize potentially conflicting desktop work for its full execution lifetime."""
from contextlib import contextmanager
from contextvars import ContextVar
import threading

_gate = threading.RLock()
_stop = ContextVar("operation_stop", default=None)
_progress = ContextVar("operation_progress", default=None)


def cancelled():
    event = _stop.get()
    return bool(event and event.is_set())


def stop_event():
    """The Stop event of the tool run on this thread (None outside one), for tools that wait on long work."""
    return _stop.get()


def report_progress(message):
    callback = _progress.get()
    if callback and not cancelled():
        callback(message)


@contextmanager
def interruptible(event, progress=None):
    marker = _stop.set(event)
    channel = _progress.set(progress)
    try:
        yield
    finally:
        _progress.reset(channel)
        _stop.reset(marker)


@contextmanager
def exclusive(required):
    if required and not _gate.acquire(timeout=1.5):
        raise BlockingIOError("Another desktop operation is still running. Its outcome is unknown.")
    try:
        yield
    finally:
        if required:
            _gate.release()
