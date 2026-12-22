"""Delivery identity for the existing Brain, live tool receiver and tool runtime."""
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from threading import Lock
import hashlib
import sqlite3
import time
import uuid

current = ContextVar("delivery", default="")
progress = ContextVar("delivery_progress", default=None)
cancel = ContextVar("delivery_cancel", default=None)
metrics = ContextVar("delivery_metrics", default=None)


@contextmanager
def measure(stage):
    start=time.perf_counter()
    try:
        yield
    finally:
        if metrics.get() is not None:
            metrics.get().append((stage,1000*(time.perf_counter()-start)))


def uid():
    return uuid.uuid4().hex


@contextmanager
def scope(identity=None, notify=None, stop=None, timings=None):
    tag = current.set(identity or uid())
    channel = progress.set(notify)
    token = cancel.set(stop)
    meter = metrics.set(timings)
    try:
        yield current.get()
    finally:
        progress.reset(channel)
        cancel.reset(token)
        metrics.reset(meter)
        current.reset(tag)


class Receipts:
    """One owner per delivery. A deliberate repeat has a different ID."""
    def __init__(self, limit=512):
        self.lock = Lock()
        self.live = set()
        self.seen = OrderedDict()
        self.limit = limit

    def claim(self, key):
        with self.lock:
            if key in self.seen or key in self.live or len(self.live) >= self.limit:
                return False
            self.live.add(key)
            return True

    def finish(self, key):
        with self.lock:
            self.live.discard(key)
            self.seen[key] = time.monotonic()
            while len(self.seen) > self.limit:
                self.seen.popitem(last=False)


@contextmanager
def once(fp, enabled, path=None):
    """A crash keeps an uncertain change reserved. Store no command text or arguments."""
    who = current.get()
    if not enabled or not who:
        yield True
        return
    from core.audit import LOG_PATH
    db = Path(path or LOG_PATH.with_name("deliveries.sqlite3"))
    db.parent.mkdir(exist_ok=True, parents=True)
    identity = hashlib.sha256((who + "\0" + fp).encode()).hexdigest()
    def record(state):
        conn = sqlite3.connect(db, timeout=1)
        try:
            with conn:
                if state == "started":
                    conn.execute("CREATE TABLE IF NOT EXISTS receipt(id TEXT PRIMARY KEY,state TEXT,started REAL)")
                    return conn.execute("INSERT OR IGNORE INTO receipt VALUES(?,?,?)",
                                        (identity,state,time.time())).rowcount == 1
                conn.execute("UPDATE receipt SET state=? WHERE id=?", (state,identity))
        finally:
            conn.close()
    if not record("started"):
        yield False
        return
    yield True
    record("returned")
