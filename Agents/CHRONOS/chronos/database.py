"""SQLite storage, transaction scope and versioned migrations."""

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from .workflow import EFFECTFUL, require

DDL = """
CREATE TABLE project (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, phase TEXT NOT NULL);
CREATE TABLE revision (project TEXT REFERENCES project(id), version INTEGER, spec TEXT NOT NULL, reason TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(project,version));
CREATE TABLE task (project TEXT REFERENCES project(id), id TEXT, state TEXT NOT NULL, active TEXT, tries INTEGER DEFAULT 0, due REAL DEFAULT 0, outcome TEXT, PRIMARY KEY(project,id));
CREATE INDEX ready ON task(project,state,due);
CREATE TABLE attempt (id TEXT PRIMARY KEY, project TEXT, task TEXT, revision INTEGER, worker TEXT, started REAL, expires REAL, ended REAL, state TEXT, token TEXT, demand TEXT, costs TEXT, receipt TEXT, evidence TEXT, FOREIGN KEY(project,task) REFERENCES task(project,id));
CREATE INDEX active_attempt ON attempt(state,expires);
CREATE TABLE approval (project TEXT, task TEXT, digest TEXT, expires REAL, reference TEXT, PRIMARY KEY(project,task));
CREATE TABLE event (seq INTEGER PRIMARY KEY, project TEXT, task TEXT, kind TEXT, at REAL, detail TEXT);
CREATE INDEX project_event ON event(project,seq);
CREATE TABLE checkpoint (id INTEGER PRIMARY KEY, project TEXT, at REAL, snapshot TEXT);
CREATE TABLE policy (id INTEGER PRIMARY KEY CHECK(id=1), caps TEXT, budgets TEXT);
CREATE TABLE reminder (scope TEXT, id TEXT, payload TEXT, due REAL, state TEXT, last TEXT, PRIMARY KEY(scope,id));
CREATE TABLE memory (scope TEXT, id TEXT, version INTEGER, value TEXT, source TEXT, expires REAL, PRIMARY KEY(scope,id));
CREATE TABLE timing (project TEXT, id TEXT, stage TEXT, start REAL, finish REAL, units TEXT, PRIMARY KEY(project,id));
"""


def dump(x):
    return json.dumps(x, allow_nan=False, separators=(",", ":"), sort_keys=True)


class Database:
    def __init__(self, path, clock=time.time):
        self.path = Path(path)
        self.clock = clock
        with self.tx() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            require(version in (0, 1, 2, 3), "Unsupported database version.")
            if version == 0:
                require(
                    not db.execute(
                        "SELECT 1 FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' LIMIT 1"
                    ).fetchone(),
                    "Existing database belongs to another application.",
                )
                for statement in DDL.split(";"):
                    if statement.strip():
                        db.execute(statement)
                db.execute("INSERT INTO policy VALUES(1,?,?)", (dump({"slots": 1}), "{}"))
                db.execute("PRAGMA user_version=1")
                db.execute("PRAGMA application_id=1128813135")
            else:
                require(
                    db.execute("PRAGMA application_id").fetchone()[0] == 1128813135,
                    "Unrecognized operations database.",
                )
            if version < 2:
                db.execute(
                    "CREATE TABLE resource_floor (kind TEXT, name TEXT, demand TEXT, costs TEXT, PRIMARY KEY(kind,name))"
                )
                db.execute("PRAGMA user_version=2")
            if version < 3:
                db.execute(
                    "CREATE TABLE dispatch (attempt TEXT PRIMARY KEY REFERENCES attempt(id), reserved_at REAL NOT NULL)"
                )
                db.execute(
                    "CREATE TABLE inbox (seq INTEGER PRIMARY KEY, scope TEXT NOT NULL, occurrence TEXT NOT NULL UNIQUE,"
                    " reminder TEXT NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL, delivered_at REAL NOT NULL)"
                )
                db.execute("CREATE INDEX scoped_inbox ON inbox(scope,seq)")
                # Earlier releases could have returned a dispatch grant without recording it.
                active = db.execute(
                    "SELECT a.id,a.project,a.task,r.spec FROM attempt a JOIN revision r "
                    "ON r.project=a.project AND r.version=a.revision WHERE a.state='RUNNING'"
                ).fetchall()
                for row in active:
                    task = next(t for t in json.loads(row["spec"])["tasks"] if t["id"] == row["task"])
                    if task.get("operation") in EFFECTFUL:
                        db.execute(
                            "UPDATE attempt SET state='RECOVERY_REQUIRED' WHERE id=?", (row["id"],)
                        )
                        db.execute(
                            "UPDATE task SET state='RECOVERY_REQUIRED' WHERE project=? AND id=? AND active=?",
                            (row["project"], row["task"], row["id"]),
                        )
                        self.event(
                            db,
                            row["project"],
                            row["task"],
                            "state_changed",
                            previous="RUNNING",
                            state="RECOVERY_REQUIRED",
                            attempt=row["id"],
                            reason="Pre-upgrade dispatch outcome requires reconciliation.",
                        )
                db.execute("PRAGMA user_version=3")

    @contextmanager
    def tx(self, write=True):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def backup(self, target):
        target = Path(target)
        with target.open("xb"):
            pass
        src = sqlite3.connect(self.path)
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
            require(
                dst.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "Backup integrity failure."
            )
        finally:
            src.close()
            dst.close()

    def event(self, db, p, t, kind, **detail):
        db.execute(
            "INSERT INTO event(project,task,kind,at,detail) VALUES(?,?,?,?,?)",
            (p, t, kind, self.clock(), dump(detail)),
        )

    def events(self, p, after=0, limit=250):
        require(type(limit) is int and 1 <= limit <= 1000, "Invalid page size.")
        with self.tx(False) as db:
            return [
                dict(r) | {"detail": json.loads(r["detail"])}
                for r in db.execute(
                    "SELECT * FROM event WHERE project=? AND seq>? ORDER BY seq LIMIT ?",
                    (p, after, limit),
                )
            ]

    def prune(self, p, keep_checkpoints=20):
        """Compact superseded snapshots only. Keep attempts, receipts and audit history."""
        require(
            type(keep_checkpoints) is int and keep_checkpoints >= 1, "Keep at least one checkpoint."
        )
        with self.tx() as db:
            db.execute(
                "DELETE FROM checkpoint WHERE project=? AND id NOT IN (SELECT id FROM checkpoint WHERE project=? ORDER BY id DESC LIMIT ?)",
                (p, p, keep_checkpoints),
            )
            db.execute("DELETE FROM memory WHERE expires<=?", (self.clock(),))
