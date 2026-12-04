"""Experiment tracking in a local SQLite file inside the host-approved workspace.

Records runs with configuration, dataset version, seed, library versions, metrics, status
and timing. Runs are append-only; a run's metrics cannot be edited after it is finished
(corrections are new runs referencing the old one). ``compare`` and ``reproducibility``
read runs back. No network, no heavyweight tracking platform.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..contracts import jsonable
from ..schemas import TaskError

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, experiment TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL,
  config TEXT NOT NULL, dataset_version TEXT, seed INTEGER, versions TEXT NOT NULL,
  metrics TEXT NOT NULL, notes TEXT, parent TEXT, created TEXT NOT NULL, finished TEXT
);
CREATE INDEX IF NOT EXISTS runs_experiment ON runs(experiment);
"""


class Tracker:
    def __init__(self, workspace: Path):
        self.path = Path(workspace) / "experiments.sqlite3"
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

    def record(self, experiment: str, kind: str, config: dict, metrics: dict, versions: dict, dataset_version: str | None = None, seed: int | None = None,
               status: str = "finished", notes: str | None = None, parent: str | None = None) -> str:
        if len(json.dumps(jsonable(metrics))) > 500_000:
            raise TaskError("resource_budget", "Run metrics exceed 500 KB; store large outputs as artifacts and reference them.")
        run_id = f"run-{uuid.uuid4().hex[:12]}"
        now = datetime.now(UTC).isoformat()
        with self._db() as db:
            db.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (run_id, experiment, kind, status, json.dumps(jsonable(config), sort_keys=True), dataset_version, seed, json.dumps(versions, sort_keys=True),
                        json.dumps(jsonable(metrics), sort_keys=True), notes, parent, now, now if status != "running" else None))
        return run_id

    def get(self, run_id: str) -> dict:
        with self._db() as db:
            row = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            raise TaskError("unknown_run", f"No run {run_id}.")
        return self._row(row)

    def list_runs(self, experiment: str | None = None, limit: int = 50) -> list[dict]:
        with self._db() as db:
            rows = db.execute("SELECT * FROM runs WHERE (? IS NULL OR experiment = ?) ORDER BY created DESC LIMIT ?", (experiment, experiment, limit)).fetchall()
        return [self._row(r) for r in rows]

    @staticmethod
    def _row(row: sqlite3.Row) -> dict:
        d = dict(row)
        for k in ("config", "versions", "metrics"):
            d[k] = json.loads(d[k])
        return d

    def compare(self, run_ids: list[str], metric_paths: list[str]) -> list[dict]:
        out = []
        for rid in run_ids:
            r = self.get(rid)
            vals = {}
            for path in metric_paths:
                cur: Any = r["metrics"]
                for part in path.split("."):
                    cur = cur.get(part) if isinstance(cur, dict) else None
                vals[path] = cur
            out.append({"run": rid, "experiment": r["experiment"], "dataset_version": r["dataset_version"], "seed": r["seed"], "config": r["config"], "values": vals})
        return out


def reproducibility(a: dict, b: dict, metric_paths: list[str], tolerance: float = 1e-9) -> dict:
    """Compare two runs of the same configuration: identical inputs should give identical metrics."""
    same_inputs = a["config"] == b["config"] and a["dataset_version"] == b["dataset_version"] and a["seed"] == b["seed"]
    same_env = a["versions"] == b["versions"]
    diffs = {}
    for path in metric_paths:
        va, vb = _get(a["metrics"], path), _get(b["metrics"], path)
        if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
            diffs[path] = abs(va - vb)
        else:
            diffs[path] = 0.0 if va == vb else None
    reproduced = same_inputs and all(d is not None and d <= tolerance for d in diffs.values())
    return {"same_inputs": same_inputs, "same_environment": same_env, "differences": diffs, "reproduced": reproduced,
            "note": None if same_env else "Library or Python versions differ between runs; small numeric differences can be expected."}


def _get(d: dict, path: str) -> Any:
    cur: Any = d
    for part in path.split("."):
        cur = cur.get(part) if isinstance(cur, dict) else None
    return cur
