"""Lightweight model registry (SQLite in the workspace).

QUANTUM registers trained models as ``candidate`` with their dataset version, configuration,
metrics, library versions and (for linear models) a JSON-only artifact. Approval, activation
and retirement are host/user actions (CLI ``--approve-model`` or JARVIS after the user
confirms); ``execute_task`` never approves or deploys. Approving a new version of a model
name records the previously approved version as its rollback reference.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from ..contracts import jsonable
from ..schemas import Status, TaskError

SCHEMA = """
CREATE TABLE IF NOT EXISTS models (
  name TEXT NOT NULL, version INTEGER NOT NULL, status TEXT NOT NULL, task TEXT NOT NULL,
  family TEXT NOT NULL, dataset_version TEXT, config TEXT NOT NULL, metrics TEXT NOT NULL,
  versions TEXT NOT NULL, artifact_id TEXT, run_id TEXT, rollback_to INTEGER,
  created TEXT NOT NULL, decided TEXT, decided_by TEXT, notes TEXT,
  PRIMARY KEY (name, version)
);
"""
STATUSES = ("candidate", "approved", "rejected", "retired")


class ModelRegistry:
    def __init__(self, workspace: Path):
        self.path = Path(workspace) / "model_registry.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:  # commit or roll back
                yield db
        finally:
            db.close()

    def register(self, name: str, task: str, family: str, dataset_version: str | None, config: dict, metrics: dict, versions: dict, artifact_id: str | None, run_id: str | None) -> dict:
        now = datetime.now(UTC).isoformat()
        with self._db() as db:
            v = (db.execute("SELECT MAX(version) FROM models WHERE name = ?", (name,)).fetchone()[0] or 0) + 1
            db.execute("INSERT INTO models VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (name, v, "candidate", task, family, dataset_version, json.dumps(jsonable(config)), json.dumps(jsonable(metrics)), json.dumps(versions), artifact_id, run_id, None, now, None, None, None))
        return {"name": name, "version": v, "status": "candidate"}

    def decide(self, name: str, version: int, status: str, by: str, notes: str | None = None) -> dict:
        """Host/user action only. Not reachable from execute_task."""
        if status not in {"approved", "rejected", "retired"}:
            raise TaskError("invalid_inputs", "status must be approved, rejected or retired.", Status.FAILED)
        now = datetime.now(UTC).isoformat()
        with self._db() as db:
            row = db.execute("SELECT status FROM models WHERE name = ? AND version = ?", (name, version)).fetchone()
            if row is None:
                raise TaskError("unknown_model", f"No model {name} v{version}.", Status.FAILED)
            rollback = None
            if status == "approved":
                prev = db.execute("SELECT version FROM models WHERE name = ? AND status = 'approved' AND version != ?", (name, version)).fetchone()
                if prev:
                    rollback = prev[0]
                    db.execute("UPDATE models SET status = 'retired', decided = ?, decided_by = ? WHERE name = ? AND version = ?", (now, by, name, rollback))
            db.execute("UPDATE models SET status = ?, decided = ?, decided_by = ?, notes = ?, rollback_to = COALESCE(?, rollback_to) WHERE name = ? AND version = ?",
                       (status, now, by, notes, rollback, name, version))
        return {"name": name, "version": version, "status": status, "rollback_to": rollback}

    def list_models(self, name: str | None = None) -> list[dict]:
        with self._db() as db:
            rows = db.execute("SELECT * FROM models WHERE (? IS NULL OR name = ?) ORDER BY name, version", (name, name)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            for k in ("config", "metrics", "versions"):
                d[k] = json.loads(d[k])
            out.append(d)
        return out
