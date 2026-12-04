"""Host-managed, explicitly approved specialist memory in a scoped SQLite store.

Only the trusted host writes memory (approved=True after the user agrees). TITAN reads
records during a task only when the host grants memory_read and lists the record ID in
ExecutionContext.approved_memory_ids. Every write is versioned with provenance; the
oldest versions are pruned beyond max_versions. Nothing here copies conversation history.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from .safety import sensitive
from .schemas import Status, TaskError, valid_id
from .tools.contracts import BRIEF, DATE, HTTPS, NOTE, STR, arr, check_schema, enum, obj

KINDS = {
    "business_idea": obj({"title": STR, "brief": BRIEF}),
    "product_concept": obj({"name": STR, "description": NOTE, "features": arr(STR, 50, 0)}, ["name", "description"]),
    "project_requirements": obj({"title": STR, "requirements": arr(NOTE, 50)}),
    "research_reference": obj({"name": STR, "publisher": STR, "url": HTTPS, "date": DATE, "notes": NOTE}, ["name", "publisher", "url", "date"]),
    "strategy_document": obj({"title": STR, "summary": {"type": "string", "minLength": 1, "maxLength": 4000}, "approved_on": DATE}),
    "analytical_preference": obj({"summary_style": enum("brief", "detailed"), "depth": enum("quick", "standard", "deep")}, []),
    "business_assumption": obj({"statement": NOTE, "status": enum("untested", "testing", "validated", "invalidated"), "evidence": NOTE}, ["statement", "status"]),
    "evaluated_opportunity": obj({"name": STR, "verdict": NOTE, "evaluated_on": DATE, "notes": NOTE}, ["name", "verdict", "evaluated_on"]),
    "template": obj({"steps": arr(obj({"tool": STR, "inputs": {"type": "object"}}), 12)}),
}


class ScopedMemory:
    """A trusted host constructs one handle per project, never from wire parameters."""

    def __init__(self, database: Path | str, scope: str, *, max_entries: int = 64, max_bytes: int = 131072, max_versions: int = 5):
        if not valid_id(scope) or min(max_entries, max_bytes, max_versions) < 1:
            raise ValueError("Invalid scope or memory limit.")
        self.database, self.scope = Path(database), scope
        self.max_entries, self.max_bytes, self.max_versions = max_entries, max_bytes, max_versions
        with self.connection() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS titan_memory (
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
            raise TaskError("memory_approval", "An explicit host approval is required to store memory.", Status.BLOCKED)
        if not valid_id(item_id) or kind not in KINDS or not isinstance(provenance, str) or not 1 <= len(provenance.strip()) <= 240:
            raise ValueError("Invalid memory ID, kind or provenance.")
        check_schema(payload, KINDS[kind])
        if sensitive([item_id, payload, provenance]):
            raise TaskError("sensitive_memory", "Credential-shaped content is excluded from memory.", Status.BLOCKED)
        for key in ("date", "approved_on", "evaluated_on"):
            if key in payload:
                date.fromisoformat(payload[key])
        if kind == "template":
            from .tools.registry import REGISTRY

            for s in payload["steps"]:
                spec = REGISTRY.get(s["tool"])
                if spec is None:
                    raise ValueError("Unknown template tool.")
                check_schema(s["inputs"], spec.inputs)
        data = json.dumps(payload, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
        size = len((item_id + kind + data + provenance).encode("utf8"))
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            ids = db.execute("SELECT COUNT(DISTINCT id) FROM titan_memory WHERE scope=? AND id<>?", (self.scope, item_id)).fetchone()[0]
            current = db.execute("SELECT COALESCE(MAX(version),0) FROM titan_memory WHERE scope=? AND id=?", (self.scope, item_id)).fetchone()[0]
            kinds = {r[0] for r in db.execute("SELECT DISTINCT kind FROM titan_memory WHERE scope=? AND id=?", (self.scope, item_id))}
            if kinds and kinds != {kind}:
                raise ValueError("A memory ID keeps one kind across versions.")
            version = current + 1
            db.execute(
                "DELETE FROM titan_memory WHERE scope=? AND id=? AND version<=?",
                (self.scope, item_id, version - self.max_versions),
            )
            used = db.execute("SELECT COALESCE(SUM(size),0) FROM titan_memory WHERE scope=?", (self.scope,)).fetchone()[0]
            if ids + 1 > self.max_entries or used + size > self.max_bytes:
                raise TaskError("memory_limit", "The scoped memory limit would be exceeded.", Status.BLOCKED)
            db.execute(
                "INSERT INTO titan_memory VALUES(?,?,?,?,?,?,?,?)",
                (self.scope, item_id, version, kind, data, provenance, datetime.now(UTC).isoformat(), size),
            )
        return version

    @staticmethod
    def unpack(row: sqlite3.Row | None) -> dict | None:
        if row is None:
            return None
        return {
            "id": row["id"],
            "version": row["version"],
            "kind": row["kind"],
            "payload": json.loads(row["payload"]),
            "provenance": row["provenance"],
            "updated": row["updated"],
        }

    def get(self, item_id: str, version: int | None = None) -> dict | None:
        with self.connection() as db:
            if version is None:
                row = db.execute("SELECT * FROM titan_memory WHERE scope=? AND id=? ORDER BY version DESC LIMIT 1", (self.scope, item_id)).fetchone()
            else:
                row = db.execute("SELECT * FROM titan_memory WHERE scope=? AND id=? AND version=?", (self.scope, item_id, version)).fetchone()
            return self.unpack(row)

    def history(self, item_id: str) -> list[dict]:
        with self.connection() as db:
            return [
                {"version": r["version"], "updated": r["updated"], "provenance": r["provenance"]}
                for r in db.execute("SELECT version, updated, provenance FROM titan_memory WHERE scope=? AND id=? ORDER BY version", (self.scope, item_id))
            ]

    def entries(self, kind: str | None = None) -> list[dict]:
        with self.connection() as db:
            rows = db.execute(
                "SELECT id, kind, MAX(version) AS version, MAX(updated) AS updated FROM titan_memory WHERE scope=? GROUP BY id, kind ORDER BY id",
                (self.scope,),
            ).fetchall()
        return [dict(r) for r in rows if kind is None or r["kind"] == kind]

    def export(self) -> dict[str, Any]:
        records = [self.get(r["id"]) for r in self.entries()]
        return {"scope": self.scope, "records": [{**r, "history": self.history(r["id"])} for r in records if r]}

    def delete(self, item_id: str) -> bool:
        with self.connection() as db:
            return bool(db.execute("DELETE FROM titan_memory WHERE scope=? AND id=?", (self.scope, item_id)).rowcount)

    def usage(self) -> dict:
        with self.connection() as db:
            ids, size = db.execute("SELECT COUNT(DISTINCT id), COALESCE(SUM(size),0) FROM titan_memory WHERE scope=?", (self.scope,)).fetchone()
        return {"entries": ids, "bytes": size, "max_entries": self.max_entries, "max_bytes": self.max_bytes, "max_versions": self.max_versions}
