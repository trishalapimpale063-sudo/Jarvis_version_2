"""Optional, scoped, user-approved quantitative memory (SQLite, standard library only).

Only the trusted host writes, and only with ``approved=True`` after the user agrees. QUANTUM
reads a record during a task only when the host grants ``memory_read`` and lists its ID in
``ExecutionContext.approved_memory_ids``. Kinds have closed schemas; raw datasets cannot be
stored (no row-level tables, 16 KB per record), so memory holds metadata, configurations and
results, not data about people. Every write keeps provenance and a version; review,
correction (new version), deletion, export and retention limits are built in. Original
datasets, temporary task state, experiment artifacts and this memory are separate stores.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .contracts import NOTE, STR, arr, check_schema, enum, obj
from .safety import sensitive
from .schemas import Status, TaskError, valid_id

OBJ = {"type": "object", "maxProperties": 60}
KINDS = {
    "dataset_metadata": obj({"name": STR, "version": STR, "rows": {"type": "integer"}, "columns": arr(STR, 500, 0), "units": OBJ, "collected": {"type": ["string", "null"]}, "notes": NOTE}, ["name", "version"]),
    "analysis_objective": obj({"objective": NOTE, "target": {"type": ["string", "null"]}, "success_criteria": NOTE}, ["objective"]),
    "experiment_config": obj({"name": STR, "config": OBJ}),
    "evaluation_result": obj({"subject": STR, "metric": STR, "value": {"type": "number"}, "dataset_version": STR, "date": STR, "notes": NOTE}, ["subject", "metric", "value", "date"]),
    "benchmark_history": obj({"suite": STR, "model": STR, "category": STR, "accuracy": {"type": "number"}, "n": {"type": "integer"}, "date": STR}, ["suite", "model", "accuracy", "n", "date"]),
    "preprocessing_config": obj({"name": STR, "steps": arr({"type": "object"}, 40)}),
    "quality_issue": obj({"dataset_version": STR, "check": STR, "columns": arr(STR, 10, 0), "status": enum("open", "resolved", "accepted"), "notes": NOTE}, ["dataset_version", "check", "status"]),
    "analytical_preference": obj({"alpha": {"type": "number", "minimum": 0.001, "maximum": 0.2}, "interpretability": enum("high", "any"), "folds": {"type": "integer", "minimum": 2, "maximum": 20},
                                  "seed": {"type": "integer", "minimum": 0}}, []),
    "routing_recommendation": obj({"category": STR, "model": STR, "evidence": NOTE, "date": STR, "status": enum("proposed", "approved", "rejected")}, ["category", "model", "evidence", "date", "status"]),
}
MAX_RECORD_BYTES = 16384


class ScopedMemory:
    """A trusted host constructs one handle per scope, never from wire parameters."""

    def __init__(self, database: Path | str, scope: str, *, max_entries: int = 128, max_versions: int = 5, retention_days: int | None = 365):
        if not valid_id(scope) or min(max_entries, max_versions) < 1 or (retention_days is not None and retention_days < 1):
            raise ValueError("Invalid scope or memory limit.")
        self.database, self.scope = Path(database), scope
        self.max_entries, self.max_versions, self.retention_days = max_entries, max_versions, retention_days
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS quantum_memory (
                scope TEXT NOT NULL, id TEXT NOT NULL, version INTEGER NOT NULL, kind TEXT NOT NULL,
                payload TEXT NOT NULL, provenance TEXT NOT NULL, updated TEXT NOT NULL,
                PRIMARY KEY (scope, id, version))""")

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
        data = json.dumps(payload, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
        if len(data.encode()) > MAX_RECORD_BYTES:
            raise TaskError("memory_too_large", "Memory records are limited to 16 KB; store datasets and large results as artifacts instead.", Status.BLOCKED)
        now = datetime.now(UTC).isoformat()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            others = db.execute("SELECT COUNT(DISTINCT id) FROM quantum_memory WHERE scope=? AND id<>?", (self.scope, item_id)).fetchone()[0]
            if others >= self.max_entries:
                raise TaskError("memory_full", f"Memory scope {self.scope} holds the maximum of {self.max_entries} items.", Status.BLOCKED)
            v = (db.execute("SELECT MAX(version) FROM quantum_memory WHERE scope=? AND id=?", (self.scope, item_id)).fetchone()[0] or 0) + 1
            db.execute("INSERT INTO quantum_memory VALUES (?,?,?,?,?,?,?)", (self.scope, item_id, v, kind, data, provenance.strip(), now))
            db.execute("DELETE FROM quantum_memory WHERE scope=? AND id=? AND version<=?", (self.scope, item_id, v - self.max_versions))
        return v

    def _expired(self, updated: str) -> bool:
        return self.retention_days is not None and datetime.fromisoformat(updated) < datetime.now(UTC) - timedelta(days=self.retention_days)

    def get(self, item_id: str) -> dict | None:
        with self.connection() as db:
            row = db.execute("SELECT * FROM quantum_memory WHERE scope=? AND id=? ORDER BY version DESC LIMIT 1", (self.scope, item_id)).fetchone()
        if row is None or self._expired(row["updated"]):
            return None
        return {"id": row["id"], "version": row["version"], "kind": row["kind"], "payload": json.loads(row["payload"]), "provenance": row["provenance"], "updated": row["updated"]}

    def review(self) -> list[dict]:
        with self.connection() as db:
            rows = db.execute("SELECT id, MAX(version) AS version, kind, provenance, updated FROM quantum_memory WHERE scope=? GROUP BY id ORDER BY id", (self.scope,)).fetchall()
        return [dict(r) | {"expired": self._expired(r["updated"])} for r in rows]

    def history(self, item_id: str) -> list[dict]:
        with self.connection() as db:
            rows = db.execute("SELECT * FROM quantum_memory WHERE scope=? AND id=? ORDER BY version", (self.scope, item_id)).fetchall()
        return [{"version": r["version"], "payload": json.loads(r["payload"]), "provenance": r["provenance"], "updated": r["updated"]} for r in rows]

    def delete(self, item_id: str) -> int:
        with self.connection() as db:
            return db.execute("DELETE FROM quantum_memory WHERE scope=? AND id=?", (self.scope, item_id)).rowcount

    def purge_expired(self) -> int:
        if self.retention_days is None:
            return 0
        cutoff = (datetime.now(UTC) - timedelta(days=self.retention_days)).isoformat()
        with self.connection() as db:
            return db.execute("DELETE FROM quantum_memory WHERE scope=? AND updated<?", (self.scope, cutoff)).rowcount

    def export(self) -> dict[str, Any]:
        return {"scope": self.scope, "exported": datetime.now(UTC).isoformat(), "items": {r["id"]: self.history(r["id"]) for r in self.review()}}
