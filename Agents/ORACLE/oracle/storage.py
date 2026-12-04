"""Explicit project-scoped retention and host-owned volatile checkpoints."""

import json
import sqlite3
import time
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .schemas import valid_id


class ScopedMemory:
    def __init__(self, path, scope, *, retention_days=30, max_records=64):
        if (
            not valid_id(scope)
            or not 1 <= retention_days <= 365
            or not 1 <= max_records <= 1000
        ):
            raise ValueError("Invalid memory scope or retention limit.")
        self.path, self.scope = Path(path), scope
        self.days, self.limit = retention_days, max_records
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS memory(
                scope TEXT, id TEXT, version INTEGER, saved TEXT, expires TEXT, payload TEXT,
                PRIMARY KEY(scope,id))""")

    def save(self, key, payload):
        if not valid_id(key):
            raise ValueError("Invalid memory identifier.")
        raw = json.dumps(payload, allow_nan=False)
        if len(raw) > 100000:
            raise ValueError("Memory item exceeds size limit.")
        now = datetime.now(timezone.utc)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "DELETE FROM memory WHERE scope=? AND expires<=?",
                (self.scope, now.isoformat()),
            )
            db.execute(
                """INSERT INTO memory VALUES(?,?,1,?,?,?) ON CONFLICT(scope,id) DO UPDATE
                SET version=memory.version+1,saved=excluded.saved,expires=excluded.expires,payload=excluded.payload""",
                (
                    self.scope,
                    key,
                    now.isoformat(),
                    (now + timedelta(days=self.days)).isoformat(),
                    raw,
                ),
            )
            db.execute(
                """DELETE FROM memory WHERE scope=? AND id IN
                (SELECT id FROM memory WHERE scope=? ORDER BY saved DESC LIMIT -1 OFFSET ?)""",
                (self.scope, self.scope, self.limit),
            )
            return db.execute(
                "SELECT version FROM memory WHERE scope=? AND id=?", (self.scope, key)
            ).fetchone()[0]

    def export(self, ids=None):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "DELETE FROM memory WHERE scope=? AND expires<=?",
                (self.scope, datetime.now(timezone.utc).isoformat()),
            )
            rows = db.execute(
                "SELECT id,version,saved,expires,payload FROM memory WHERE scope=? ORDER BY id",
                (self.scope,),
            )
            return [
                {
                    "id": k,
                    "version": v,
                    "saved": s,
                    "expires": e,
                    "payload": json.loads(p),
                }
                for k, v, s, e, p in rows
                if ids is None or k in ids
            ]

    def review(self):
        return [
            {k: v for k, v in row.items() if k != "payload"} for row in self.export()
        ]

    def delete(self, key):
        with closing(sqlite3.connect(self.path)) as db, db:
            return bool(
                db.execute(
                    "DELETE FROM memory WHERE scope=? AND id=?", (self.scope, key)
                ).rowcount
            )


@dataclass
class Session:
    signature: str
    deadline: float
    sources: dict = field(default_factory=dict)
    finished: set = field(default_factory=set)
    visited: set = field(default_factory=set)
    branches: list = field(default_factory=list)
    searches: int = 0
    documents: int = 0
    cache: dict = field(default_factory=dict)
    unavailable: set = field(default_factory=set)
    warnings: list = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    bundle: dict = field(default_factory=dict)


class Checkpoints:
    """Pass one instance per authorization scope. Resume is explicit and single-owner."""

    def __init__(self):
        self.entries = {}
        self.active = set()

    def begin(self, task_id, signature, seconds, resume):
        self.entries = {
            k: v
            for k, v in self.entries.items()
            if v.deadline > time.monotonic() or k in self.active
        }
        if task_id in self.active:
            raise ValueError("Another execution owns this task.")
        if resume:
            state = self.entries.get(task_id)
            if state is None or state.signature != signature:
                raise ValueError(
                    "Checkpoint expired, unavailable or authorization changed."
                )
        else:
            if task_id in self.entries or len(self.entries) >= 16:
                raise ValueError("Checkpoint store full or task already exists.")
            state = Session(signature, time.monotonic() + seconds)
            self.entries[task_id] = state
        self.active.add(task_id)
        return state

    def release(self, task_id, keep):
        self.active.discard(task_id)
        if not keep:
            self.entries.pop(task_id, None)

    def inspect(self, task_id):
        state = self.entries.get(task_id)
        if not state or state.deadline <= time.monotonic():
            return None
        return {
            "branches": list(state.branches),
            "completed_operations": sorted(state.finished),
            "source_ids": list(state.sources),
            "searches": state.searches,
            "documents": state.documents,
            "remaining_seconds": max(0, state.deadline - time.monotonic()),
            "progress": deepcopy(state.bundle),
        }
