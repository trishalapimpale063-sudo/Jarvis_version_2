"""
core/routines — requests JARVIS carries out by itself on a schedule ("every weekday at 8am, summarise my unread email
and today's calendar").

A routine is the user's own request, saved with a schedule. When it is due, it is answered exactly as if the user had
typed it in the chat: same brain, same tools, same safety checks (core/safety treats the saved words as the user's
words for that run, so it may act on what they name and must still ask about anything else). Results appear in the
chat and in the routine's history.

Missed runs (the PC was off or asleep) run once when JARVIS is back, never several times in a row.
Storage: memory/routines.db ("JARVIS_ROUTINES_DB" overrides it). At most 50 routines, at most one run at a time.

Model and polling loop adapted from OpenJarvis's TaskScheduler (https://github.com/open-jarvis/OpenJarvis),
src/openjarvis/scheduler/scheduler.py and store.py, Apache License 2.0 (see THIRD_PARTY_NOTICES.md).
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from core.routines.schedule import BadSchedule, Spec, parse

MAX_ROUTINES = 50
POLL_SECONDS = 20.0
RESULT_CHARS = 4000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS routines (
    id TEXT PRIMARY KEY, name TEXT, prompt TEXT NOT NULL, kind TEXT, value TEXT, said TEXT,
    status TEXT DEFAULT 'active', next_run REAL, last_run REAL, created REAL);
CREATE TABLE IF NOT EXISTS runs (
    routine_id TEXT, started REAL, finished REAL, ok INTEGER, result TEXT);
CREATE INDEX IF NOT EXISTS runs_by_routine ON runs(routine_id, started);
"""


@dataclass
class Routine:
    id: str
    name: str
    prompt: str
    kind: str
    value: str
    said: str
    status: str
    next_run: float | None
    last_run: float | None

    @property
    def spec(self) -> Spec:
        return Spec(self.kind, self.value, self.said)

    def describe(self) -> str:
        nxt = datetime.fromtimestamp(self.next_run).strftime("%a %d %b %H:%M") if self.next_run else "not scheduled"
        state = "" if self.status == "active" else f" [{self.status}]"
        return f"{self.name}{state}: {self.said}; next {nxt}. Request: {self.prompt}"


def _db_path() -> Path:
    env = os.environ.get("JARVIS_ROUTINES_DB")
    if env:
        return Path(env)
    from memory.config_manager import get_base_dir
    return get_base_dir() / "memory" / "routines.db"


class Routines:
    def __init__(self, path: Path | None = None, runner: Callable[[str], str] | None = None,
                 clock: Callable[[], float] = time.time):
        self.path = Path(path or _db_path())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.executescript(_SCHEMA)
        self.runner = runner
        self.clock = clock
        self._lock = threading.RLock()
        self._run_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.notify: Callable[[str], None] | None = None

    # ── managing ────────────────────────────────────────────────────────────
    def _row(self, r) -> Routine:
        return Routine(*r)

    def list(self) -> list[Routine]:
        with self._lock:
            rows = self.db.execute("SELECT id, name, prompt, kind, value, said, status, next_run, last_run FROM routines "
                                   "ORDER BY created").fetchall()
        return [self._row(r) for r in rows]

    def find(self, which: str) -> Routine | None:
        w = (which or "").strip().lower()
        if not w:
            return None
        items = self.list()
        for r in items:
            if r.id.startswith(w) or r.name.lower() == w:
                return r
        hits = [r for r in items if w in r.name.lower() or w in r.prompt.lower()]
        return hits[0] if len(hits) == 1 else None

    def add(self, prompt: str, when: str, name: str = "") -> Routine:
        prompt = (prompt or "").strip()
        if not prompt:
            raise BadSchedule("say what JARVIS should do each time")
        if len(self.list()) >= MAX_ROUTINES:
            raise BadSchedule(f"there are already {MAX_ROUTINES} routines; cancel one first")
        spec = parse(when, datetime.fromtimestamp(self.clock()))
        nxt = spec.next_after(datetime.fromtimestamp(self.clock()))
        rid = uuid.uuid4().hex[:8]
        name = (name or prompt[:40]).strip()
        with self._lock, self.db:
            self.db.execute("INSERT INTO routines VALUES (?, ?, ?, ?, ?, ?, 'active', ?, NULL, ?)",
                            (rid, name, prompt, spec.kind, spec.value, spec.text, nxt.timestamp() if nxt else None,
                             self.clock()))
        return self.find(rid)

    def set_status(self, rid: str, status: str) -> None:
        with self._lock, self.db:
            if status == "active":
                r = self.find(rid)
                nxt = r.spec.next_after(datetime.fromtimestamp(self.clock())) if r else None
                self.db.execute("UPDATE routines SET status = ?, next_run = ? WHERE id = ?",
                                (status if nxt else "completed", nxt.timestamp() if nxt else None, rid))
            else:
                self.db.execute("UPDATE routines SET status = ? WHERE id = ?", (status, rid))

    def remove(self, rid: str) -> None:
        with self._lock, self.db:
            self.db.execute("DELETE FROM routines WHERE id = ?", (rid,))
            self.db.execute("DELETE FROM runs WHERE routine_id = ?", (rid,))

    def history(self, rid: str, limit: int = 5) -> list[tuple]:
        with self._lock:
            return self.db.execute("SELECT started, finished, ok, result FROM runs WHERE routine_id = ? "
                                   "ORDER BY started DESC LIMIT ?", (rid, limit)).fetchall()

    # ── running ─────────────────────────────────────────────────────────────
    def due(self) -> list[Routine]:
        now = self.clock()
        return [r for r in self.list() if r.status == "active" and r.next_run is not None and r.next_run <= now]

    def run(self, r: Routine) -> tuple[bool, str]:
        """Run one routine now, record it, and schedule the next run (skipping runs missed while the PC was off)."""
        if self.runner is None:
            return False, "Routines are not connected to the assistant yet."
        with self._run_lock:
            started = self.clock()
            try:
                from core.safety import note_user
                note_user(r.prompt, source="routine")          # the saved request counts as the user's words
            except Exception:
                pass
            try:
                result, ok = str(self.runner(r.prompt) or ""), True
            except Exception as e:
                result, ok = f"{type(e).__name__}: {e}", False
            finished = self.clock()
            nxt = r.spec.next_after(datetime.fromtimestamp(finished))
            with self._lock, self.db:
                self.db.execute("INSERT INTO runs VALUES (?, ?, ?, ?, ?)", (r.id, started, finished, int(ok), result[:RESULT_CHARS]))
                self.db.execute("UPDATE routines SET last_run = ?, next_run = ?, status = ? WHERE id = ?",
                                (finished, nxt.timestamp() if nxt else None,
                                 "active" if nxt else "completed", r.id))
            if self.notify:
                try:
                    self.notify(f"Routine '{r.name}' {'ran' if ok else 'failed'}.")
                except Exception:
                    pass
            return ok, result

    def tick(self) -> int:
        n = 0
        for r in self.due():
            if self._stop.is_set():
                break
            self.run(r)
            n += 1
        return n

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()

        def loop():
            while not self._stop.is_set():
                try:
                    self.tick()
                except Exception as e:
                    print(f"[Routines] {type(e).__name__}: {e}")
                self._stop.wait(POLL_SECONDS)
        self._thread = threading.Thread(target=loop, name="jarvis-routines", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()


_instance: Routines | None = None
_ilock = threading.Lock()


def instance() -> Routines:
    global _instance
    with _ilock:
        if _instance is None:
            _instance = Routines()
        return _instance


def reset() -> None:
    global _instance
    with _ilock:
        if _instance is not None:
            _instance.stop()
            _instance.db.close()
        _instance = None
