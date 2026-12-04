"""Optional, scoped, user-approved strategic memory (SQLite, standard library only).

Only the trusted host writes, and only with ``approved=True`` after the user agrees. NEXUS
reads a record during a task only when the host grants ``memory_read`` and lists the ID in
``ExecutionContext.approved_memory_ids``. Kinds have closed schemas: there is no free-form
or personality kind, so the store cannot hold a psychological profile. Every write keeps
provenance and a version; review, export, deletion and retention limits are built in.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from .contracts import NOTE, NUM, STR, arr, check_schema, enum, obj
from .decision.matrix import MATRIX
from .safety import sensitive
from .schemas import Status, TaskError, valid_id

DATE = {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"}
KINDS = {
    "decision_record": obj({"title": STR, "decision": NOTE, "rationale": NOTE, "decided_on": DATE, "alternatives": arr(STR, 10, 0), "status": enum("active", "superseded", "reversed")}, ["title", "decision", "decided_on"]),
    "goal": obj({"statement": NOTE, "horizon": enum("short", "medium", "long"), "approved_on": DATE}, ["statement", "approved_on"]),
    "priority": obj({"name": STR, "rank": {"type": "integer", "minimum": 1, "maximum": 100}, "weight": NUM}, ["name", "rank"]),
    "constraint": obj({"name": STR, "op": enum("<=", "<", ">=", ">", "==", "!="), "value": {"type": ["number", "string", "boolean"]}, "unit": STR, "hard": {"type": "boolean"}}, ["name", "op", "value"]),
    "strategic_preference": obj({"risk_tolerance": enum("low", "medium", "high"), "summary_style": enum("brief", "detailed"), "depth": enum("quick", "standard", "deep")}, []),
    "decision_matrix": obj({"title": STR, "matrix": MATRIX}),
    "validation_result": obj({"hypothesis": NOTE, "result": enum("supported", "refuted", "inconclusive"), "evidence": NOTE, "date": DATE}, ["hypothesis", "result", "date"]),
    "assumption_record": obj({"statement": NOTE, "status": enum("untested", "testing", "validated", "invalidated"), "evidence": NOTE}, ["statement", "status"]),
    "milestone": obj({"name": STR, "due": DATE, "status": enum("planned", "done", "missed")}, ["name", "status"]),
    "lesson_learned": obj({"lesson": NOTE, "context": NOTE, "date": DATE}, ["lesson", "date"]),
}


class ScopedMemory:
    """A trusted host constructs one handle per project scope, never from wire parameters."""

    def __init__(self, database: Path | str, scope: str, *, max_entries: int = 64, max_bytes: int = 131072, max_versions: int = 5, retention_days: int | None = 365):
        if not valid_id(scope) or min(max_entries, max_bytes, max_versions) < 1 or (retention_days is not None and retention_days < 1):
            raise ValueError("Invalid scope or memory limit.")
        self.database, self.scope = Path(database), scope
        self.max_entries, self.max_bytes, self.max_versions, self.retention_days = max_entries, max_bytes, max_versions, retention_days
        with self.connection() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS nexus_memory (
                scope TEXT NOT NULL, id TEXT NOT NULL, version INTEGER NOT NULL, kind TEXT NOT NULL,
                payload TEXT NOT NULL, provenance TEXT NOT NULL, updated TEXT NOT NULL, size INTEGER NOT NULL,
                PRIMARY KEY (scope, id, version))"""
            )

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.database, timeout=3)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA secure_delete=ON")
            with db:
                yield db
        finally:
            db.close()

    def put(self, item_id: str, kind: str, payload: dict, provenance: str, *, approved: bool = False) -> int:
        if approved is not True:
            raise TaskError("memory_approval", "An explicit user approval is required to store memory.", Status.BLOCKED)
        if not valid_id(item_id) or kind not in KINDS or not isinstance(provenance, str) or not 1 <= len(provenance.strip()) <= 240:
            raise ValueError("Invalid memory ID, kind or provenance.")
        check_schema(payload, KINDS[kind])
        if sensitive([item_id, payload, provenance]):
            raise TaskError("sensitive_memory", "Credential-shaped content is excluded from memory.", Status.BLOCKED)
        for key in ("decided_on", "approved_on", "date", "due"):
            if key in payload:
                date.fromisoformat(payload[key])
        data = json.dumps(payload, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
        size = len((item_id + kind + data + provenance).encode("utf8"))
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            ids = db.execute("SELECT COUNT(DISTINCT id) FROM nexus_memory WHERE scope=? AND id<>?", (self.scope, item_id)).fetchone()[0]
            current = db.execute("SELECT COALESCE(MAX(version),0) FROM nexus_memory WHERE scope=? AND id=?", (self.scope, item_id)).fetchone()[0]
            kinds = {r[0] for r in db.execute("SELECT DISTINCT kind FROM nexus_memory WHERE scope=? AND id=?", (self.scope, item_id))}
            if kinds and kinds != {kind}:
                raise ValueError("A memory ID keeps one kind across versions.")
            version = current + 1
            db.execute("DELETE FROM nexus_memory WHERE scope=? AND id=? AND version<=?", (self.scope, item_id, version - self.max_versions))
            used = db.execute("SELECT COALESCE(SUM(size),0) FROM nexus_memory WHERE scope=?", (self.scope,)).fetchone()[0]
            if ids + 1 > self.max_entries or used + size > self.max_bytes:
                raise TaskError("memory_limit", "The scoped memory limit would be exceeded.", Status.BLOCKED)
            db.execute("INSERT INTO nexus_memory VALUES(?,?,?,?,?,?,?,?)", (self.scope, item_id, version, kind, data, provenance, datetime.now(UTC).isoformat(), size))
        return version

    def _expired(self, updated: str, now: datetime | None = None) -> bool:
        if self.retention_days is None:
            return False
        return datetime.fromisoformat(updated) < (now or datetime.now(UTC)) - timedelta(days=self.retention_days)

    @staticmethod
    def unpack(row: sqlite3.Row | None) -> dict | None:
        if row is None:
            return None
        return {"id": row["id"], "version": row["version"], "kind": row["kind"], "payload": json.loads(row["payload"]), "provenance": row["provenance"], "updated": row["updated"]}

    def get(self, item_id: str, version: int | None = None) -> dict | None:
        with self.connection() as db:
            if version is None:
                row = db.execute("SELECT * FROM nexus_memory WHERE scope=? AND id=? ORDER BY version DESC LIMIT 1", (self.scope, item_id)).fetchone()
            else:
                row = db.execute("SELECT * FROM nexus_memory WHERE scope=? AND id=? AND version=?", (self.scope, item_id, version)).fetchone()
        item = self.unpack(row)
        return None if item is None or self._expired(item["updated"]) else item

    def history(self, item_id: str) -> list[dict]:
        with self.connection() as db:
            return [{"version": r["version"], "updated": r["updated"], "provenance": r["provenance"]} for r in db.execute("SELECT version, updated, provenance FROM nexus_memory WHERE scope=? AND id=? ORDER BY version", (self.scope, item_id))]

    def entries(self, kind: str | None = None) -> list[dict]:
        with self.connection() as db:
            rows = db.execute("SELECT id, kind, MAX(version) AS version, MAX(updated) AS updated FROM nexus_memory WHERE scope=? GROUP BY id, kind ORDER BY id", (self.scope,)).fetchall()
        return [dict(r) for r in rows if kind is None or r["kind"] == kind]

    def export(self) -> dict[str, Any]:
        records = [self.get(r["id"]) for r in self.entries()]
        return {"scope": self.scope, "retention_days": self.retention_days, "records": [{**r, "history": self.history(r["id"])} for r in records if r]}

    def delete(self, item_id: str) -> bool:
        with self.connection() as db:
            return bool(db.execute("DELETE FROM nexus_memory WHERE scope=? AND id=?", (self.scope, item_id)).rowcount)

    def prune_expired(self, now: datetime | None = None) -> int:
        if self.retention_days is None:
            return 0
        cutoff = ((now or datetime.now(UTC)) - timedelta(days=self.retention_days)).isoformat()
        with self.connection() as db:
            return db.execute("DELETE FROM nexus_memory WHERE scope=? AND updated<?", (self.scope, cutoff)).rowcount

    def usage(self) -> dict:
        with self.connection() as db:
            ids, size = db.execute("SELECT COUNT(DISTINCT id), COALESCE(SUM(size),0) FROM nexus_memory WHERE scope=?", (self.scope,)).fetchone()
        return {"entries": ids, "bytes": size, "max_entries": self.max_entries, "max_bytes": self.max_bytes, "max_versions": self.max_versions, "retention_days": self.retention_days}


def constraint_conflicts(stored: list[dict], current: list[dict]) -> list[str]:
    """Stored constraint records versus constraints in the current request (same target, different rule)."""
    out = []
    for item in stored:
        p = item["payload"]
        for c in current:
            if c.get("target", c.get("name", "")).strip().lower() == p["name"].strip().lower() and (c.get("op") != p["op"] or c.get("value") != p["value"]):
                out.append(
                    f"Stored constraint '{p['name']} {p['op']} {p['value']}{(' ' + p['unit']) if p.get('unit') else ''}' (memory {item['id']}, saved {item['updated'][:10]}) "
                    f"differs from the current request ('{c.get('target', c.get('name'))} {c.get('op')} {c.get('value')}'). The current instruction was used; confirm the change."
                )
    return out
